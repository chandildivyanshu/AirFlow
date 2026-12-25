from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import ValidationError

import app.llm as llm
import app.runtime as runtime
from app.providers import DEFAULT_MODEL, DEFAULT_PROVIDER, PROVIDERS, validate_model
from app.services import workflow_definition
from app.workflow import WorkflowDefinition


def test_workflow_schema_and_graph() -> None:
    definition = workflow_definition()
    WorkflowDefinition.model_validate(definition)
    graph = runtime.compile_graph(definition, InMemorySaver())
    assert set(graph.get_graph().nodes) >= {"start", "agent", "approval", "save", "end"}
    definition["nodes"][1]["type"] = "save_result"
    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


def test_provider_registry_validates_suggestions_and_custom_ids() -> None:
    assert (DEFAULT_PROVIDER, DEFAULT_MODEL) == ("deepseek", "deepseek-flash")
    for provider, spec in PROVIDERS.items():
        for model in spec.suggested_models:
            assert validate_model(provider, model) == model
    assert validate_model("openai", "custom-model-2026") == "custom-model-2026"
    assert validate_model("openrouter", "vendor/custom-model:free") == "vendor/custom-model:free"


@pytest.mark.parametrize(
    "provider,model",
    [
        ("unknown", "model"),
        ("deepseek", "demo"),
        ("deepseek", "DEMO"),
        ("openai", "anthropic/claude"),
        ("openai", "https://example.com/model"),
        ("openai", "../model"),
        ("openrouter", "openai/gpt-5/extra"),
        ("openrouter", "openai/demo"),
        ("openrouter", "https://example.com"),
        ("openrouter", "model"),
    ],
)
def test_invalid_model_ids_are_rejected(provider: str, model: str) -> None:
    with pytest.raises(ValueError):
        validate_model(provider, model)


def test_credential_source_is_pinned_and_errors_are_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def resolve(provider, workspace_id, credential_ref):
        calls.append((provider, workspace_id, credential_ref))
        raise runtime.CredentialUnavailable()

    monkeypatch.setattr(runtime, "resolve_credential", resolve)
    snapshot = {
        "agent": {"provider": "openai", "model": "gpt-5-mini", "instructions": "test"},
        "credential_ref": "workspace:old-key",
    }
    with pytest.raises(runtime.ExecutionError, match="credential is unavailable"):
        runtime._invoke_agent(snapshot, "Hello", "workspace-id")
    assert calls == [("openai", "workspace-id", "workspace:old-key")]


def test_retired_snapshot_never_calls_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args):
        pytest.fail("Unexpected credential lookup")

    monkeypatch.setattr(runtime, "resolve_credential", unexpected)
    with pytest.raises(runtime.ExecutionError, match="unsupported"):
        runtime._invoke_agent({"agent": {"model": "demo"}}, "Hello", "workspace")


def test_missing_credential_reference_never_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args):
        pytest.fail("Unexpected credential lookup")

    monkeypatch.setattr(runtime, "resolve_credential", unexpected)
    snapshot = {
        "agent": {"provider": "deepseek", "model": "deepseek-flash", "instructions": "test"}
    }
    with pytest.raises(runtime.ExecutionError, match="credential is unavailable"):
        runtime._invoke_agent(snapshot, "Hello", "workspace")


def test_completion_options_usage_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Mock result"))],
            usage={
                "prompt_tokens": 20,
                "completion_tokens": 3,
                "total_tokens": 23,
                "prompt_cache_hit_tokens": 12,
                "prompt_cache_miss_tokens": 8,
            },
            _hidden_params={"response_cost": 0.001},
        )

    library = SimpleNamespace(
        get_llm_provider=lambda **kwargs: ("deepseek-flash", "deepseek", None, None),
        completion=completion,
    )
    monkeypatch.setattr(llm, "_litellm", lambda: library)
    output, usage = llm.complete("deepseek", "deepseek-flash", "test-only", "Stable", "Input")
    assert output == "Mock result"
    assert usage["input_tokens"] == 20
    assert usage["prompt_cache_hit_tokens"] == 12
    assert usage["prompt_cache_miss_tokens"] == 8
    assert usage["cost_usd"] == 0.001
    assert len(calls) == 1
    assert calls[0]["model"] == "deepseek/deepseek-flash"
    assert calls[0]["api_base"] == "https://api.deepseek.com"
    assert calls[0]["custom_llm_provider"] == "deepseek"
    assert calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}
    assert calls[0]["max_tokens"] == 1024
    assert calls[0]["num_retries"] == calls[0]["max_retries"] == 0
    assert calls[0]["messages"] == [
        {"role": "system", "content": "Stable"},
        {"role": "user", "content": "Input"},
    ]

    def failure(**kwargs):
        raise RuntimeError("private key and provider error")

    library.completion = failure
    with pytest.raises(llm.CompletionError, match="model request failed") as error:
        llm.complete("deepseek", "deepseek-flash", "test-only", "Stable", "Input")
    assert "private key" not in str(error.value)


def test_routing_mismatch_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    library = SimpleNamespace(
        get_llm_provider=lambda **kwargs: ("model", "openai", None, None),
        completion=lambda **kwargs: pytest.fail("Unsafe route attempted"),
    )
    monkeypatch.setattr(llm, "_litellm", lambda: library)
    with pytest.raises(llm.CompletionError, match="routed safely"):
        llm.complete("openrouter", "anthropic/claude-sonnet-4.5", "test-only", "Stable", "Input")
