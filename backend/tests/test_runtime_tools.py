import importlib
import json
import socket
from types import SimpleNamespace

import httpx
import pytest
import requests
import tiktoken
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.llm as llm
import app.runtime as runtime
import app.tool_runtime as tools
from app.models import Agent, Base, Run, RunEvent, ToolOperation, Workflow, Workspace


@pytest.fixture
def setup_run(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'tools.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tools, "SessionLocal", factory)
    monkeypatch.setattr(runtime, "SessionLocal", factory)
    monkeypatch.setattr(runtime, "resolve_credential", lambda *args: "test-only-credential")
    with factory.begin() as session:
        session.add(Workspace(id="workspace", name="Test"))
        session.add(
            Agent(
                id="agent",
                workspace_id="workspace",
                name="Analyst",
                instructions="Count words",
                provider="deepseek",
                model="deepseek-flash",
                tool_ids=["text_statistics"],
                tool_call_limit=2,
            )
        )
        session.add(
            Workflow(
                id="workflow",
                workspace_id="workspace",
                agent_id="agent",
                name="Test",
                definition={},
            )
        )
        snapshot = {
            "agent": {
                "id": "agent",
                "provider": "deepseek",
                "model": "deepseek-flash",
                "instructions": "Count words",
                "tool_ids": ["text_statistics"],
                "tool_call_limit": 2,
            },
            "credential_ref": "test:reference",
        }
        session.add(
            Run(
                id="run",
                workspace_id="workspace",
                workflow_id="workflow",
                thread_id="run",
                snapshot=snapshot,
                input="Hello world",
                usage={},
                event_seq=0,
            )
        )
    yield factory, snapshot
    engine.dispose()


def provider_response(content=None, calls=None, tokens=10):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=calls))],
        usage={"prompt_tokens": tokens, "completion_tokens": 2, "total_tokens": tokens + 2},
    )


def call(name, arguments='{"text":"Hello world"}', call_id="call_1"):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def install_provider(monkeypatch, completion):
    library = SimpleNamespace(
        get_llm_provider=lambda **kwargs: ("deepseek-flash", "deepseek", None, None),
        completion=completion,
    )
    monkeypatch.setattr(llm, "_litellm", lambda: library)


def test_provider_builtin_output_and_usage_are_persisted(setup_run, monkeypatch):
    factory, _ = setup_run
    requests = []

    def completion(**kwargs):
        requests.append(kwargs)
        assert len(kwargs["tools"]) == 1
        name = kwargs["tools"][0]["function"]["name"]
        if len(requests) == 1:
            return provider_response(calls=[call(name)])
        messages = kwargs["messages"]
        assert messages[-2]["role"] == "assistant"
        assert messages[-2]["tool_calls"][0]["function"]["name"] == name
        assert json.loads(messages[-1]["content"]) == {"characters": 11, "words": 2, "lines": 1}
        return provider_response("Two words", tokens=20)

    install_provider(monkeypatch, completion)
    result = runtime._agent_node({"run_id": "run"}, "agent")
    assert result["output"] == "Two words"
    assert result["usage"]["input_tokens"] == 30
    assert result["usage"]["total_tokens"] == 34
    # A graph retry after output persistence performs no additional provider or tool calls.
    assert runtime._agent_node({"run_id": "run"}, "agent") == result
    assert len(requests) == 2
    with factory() as session:
        operations = session.scalars(select(ToolOperation)).all()
        assert len(operations) == 1 and operations[0].status == "completed"
        assert operations[0].tool == "text_statistics"
        assert "test-only-credential" not in str(operations[0].input)
        events = session.scalars(select(RunEvent).order_by(RunEvent.sequence)).all()
        assert [event.type for event in events if event.type.startswith("tool.")] == [
            "tool.started",
            "tool.completed",
        ]


def test_restart_replays_journal_without_invoking_tool_again(setup_run, monkeypatch):
    _, snapshot = setup_run
    calls = []
    original = tools.invoke_tool

    def invoke(*args):
        calls.append(args[2])
        return original(*args)

    monkeypatch.setattr(tools, "invoke_tool", invoke)
    requests = []

    def completion(**kwargs):
        requests.append(kwargs)
        if len(requests) == 1:
            return provider_response(calls=[call(kwargs["tools"][0]["function"]["name"])])
        if len(requests) == 2:
            raise RuntimeError("simulated provider outage")
        return provider_response("Done", tokens=20)

    install_provider(monkeypatch, completion)
    args = (
        "run",
        "agent",
        snapshot,
        "workspace",
        "deepseek",
        "deepseek-flash",
        "key",
        "Count",
        "Hi",
    )
    with pytest.raises(llm.CompletionError):
        tools.run_with_tools(*args)
    output, usage = tools.run_with_tools(*args)
    assert output == "Done" and usage["input_tokens"] == 30
    assert calls == ["text_statistics"]
    assert requests[1]["messages"] == requests[2]["messages"]


@pytest.mark.parametrize(
    "requested,arguments,error",
    [
        ("unknown", '{"text":"Hi"}', "unknown"),
        ("granted", '{"text":', "invalid"),
        ("granted", '{"text":"Hi","text":"Again"}', "invalid"),
        ("granted", '{"text":"Bearer abcdefghijklmnop"}', "sensitive"),
    ],
)
def test_rejects_unknown_or_unsafe_calls(setup_run, monkeypatch, requested, arguments, error):
    factory, snapshot = setup_run

    def completion(**kwargs):
        name = kwargs["tools"][0]["function"]["name"] if requested == "granted" else requested
        return provider_response(calls=[call(name, arguments)])

    install_provider(monkeypatch, completion)
    with pytest.raises(tools.ToolRuntimeError, match=error):
        tools.run_with_tools(
            "run",
            "agent",
            snapshot,
            "workspace",
            "deepseek",
            "deepseek-flash",
            "key",
            "",
            "",
        )
    with factory() as session:
        assert not session.scalars(select(ToolOperation)).all()


def test_budget_is_enforced_before_batch_execution(setup_run, monkeypatch):
    factory, snapshot = setup_run
    snapshot["agent"]["tool_call_limit"] = 1

    def completion(**kwargs):
        name = kwargs["tools"][0]["function"]["name"]
        return provider_response(calls=[call(name), call(name, call_id="call_2")])

    install_provider(monkeypatch, completion)
    with pytest.raises(tools.ToolRuntimeError, match="limit"):
        tools.run_with_tools(
            "run",
            "agent",
            snapshot,
            "workspace",
            "deepseek",
            "deepseek-flash",
            "key",
            "",
            "",
        )
    with factory() as session:
        assert not session.scalars(select(ToolOperation)).all()


def test_final_synthesis_has_no_tools_at_budget(setup_run, monkeypatch):
    _, snapshot = setup_run
    snapshot["agent"]["tool_call_limit"] = 1
    requests = []

    def completion(**kwargs):
        requests.append(kwargs)
        if len(requests) == 1:
            return provider_response(calls=[call(kwargs["tools"][0]["function"]["name"])])
        assert "tools" not in kwargs
        return provider_response("Finished")

    install_provider(monkeypatch, completion)
    output, usage = tools.run_with_tools(
        "run",
        "agent",
        snapshot,
        "workspace",
        "deepseek",
        "deepseek-flash",
        "key",
        "",
        "",
    )
    assert output == "Finished" and usage["total_tokens"] == 24
    assert len(requests) == 2


def test_revocation_during_provider_request_prevents_invocation(setup_run, monkeypatch):
    factory, snapshot = setup_run

    def completion(**kwargs):
        with factory.begin() as session:
            session.get(Agent, "agent").tool_ids = []
        return provider_response(calls=[call(kwargs["tools"][0]["function"]["name"])])

    install_provider(monkeypatch, completion)
    monkeypatch.setattr(tools, "invoke_tool", lambda *args: pytest.fail("Tool must not run"))
    with pytest.raises(tools.ToolRuntimeError, match="no longer available"):
        tools.run_with_tools(
            "run",
            "agent",
            snapshot,
            "workspace",
            "deepseek",
            "deepseek-flash",
            "key",
            "",
            "",
        )
    with factory() as session:
        assert not session.scalars(select(ToolOperation)).all()


def test_revoked_grant_and_wrong_workspace_are_denied(setup_run, monkeypatch):
    factory, snapshot = setup_run
    install_provider(monkeypatch, lambda **kwargs: pytest.fail("Provider must not be called"))
    with pytest.raises(tools.ToolRuntimeError, match="workspace"):
        tools.run_with_tools(
            "run",
            "agent",
            snapshot,
            "other",
            "deepseek",
            "deepseek-flash",
            "key",
            "",
            "",
        )
    with factory.begin() as session:
        session.get(Agent, "agent").tool_ids = ["format_json"]
    with pytest.raises(tools.ToolRuntimeError, match="no longer available"):
        tools.run_with_tools(
            "run",
            "agent",
            snapshot,
            "workspace",
            "deepseek",
            "deepseek-flash",
            "key",
            "",
            "",
        )


def test_deepseek_litellm_adapter_tool_round_trip_offline(setup_run, monkeypatch):
    _, snapshot = setup_run
    payloads = []

    def response_body(raw):
        payload = json.loads(raw)
        payloads.append(payload)
        if len(payloads) == 1:
            name = payload["tools"][0]["function"]["name"]
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [call(name)],
            }
            finish = "tool_calls"
        else:
            assert payload["messages"][-1]["role"] == "tool"
            assert json.loads(payload["messages"][-1]["content"])["words"] == 2
            message, finish = {"role": "assistant", "content": "Two words"}, "stop"
        return {
            "id": "mock",
            "object": "chat.completion",
            "created": 1,
            "model": "deepseek-flash",
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
        }

    def httpx_send(self, request, **kwargs):
        return httpx.Response(200, json=response_body(request.content), request=request)

    def requests_send(self, request, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(response_body(request.body)).encode()
        response.headers["Content-Type"] = "application/json"
        response.request = request
        return response

    def no_network(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(httpx.Client, "send", httpx_send)
    monkeypatch.setattr(requests.sessions.Session, "send", requests_send)
    encoding = tiktoken.Encoding(
        name="test-bytes",
        pat_str=r"(?s).+",
        mergeable_ranks={bytes([value]): value for value in range(256)},
        special_tokens={"<|endoftext|>": 256},
    )
    llm._litellm()
    monkeypatch.setattr(importlib.import_module("litellm.main"), "_get_encoding", lambda: encoding)
    monkeypatch.setattr(tiktoken, "get_encoding", lambda name: encoding)
    monkeypatch.setattr(
        importlib.import_module("tiktoken.model"),
        "get_encoding",
        lambda name: encoding,
    )
    output, usage = tools.run_with_tools(
        "run",
        "agent",
        snapshot,
        "workspace",
        "deepseek",
        "deepseek-flash",
        "key",
        "",
        "Hello",
    )
    assert output == "Two words"
    assert usage["total_tokens"] == 24
    assert len(payloads) == 2
