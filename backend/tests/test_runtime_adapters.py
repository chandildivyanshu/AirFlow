"""Exercise real LiteLLM adapters with local HTTP responses and blocked DNS."""

import importlib
import socket
from urllib.parse import urlsplit

import httpx
import pytest
import requests
import tiktoken

import app.llm as llm
from app.llm import complete
from app.providers import PROVIDERS

SUGGESTIONS = [
    (provider, model, 200)
    for provider, spec in PROVIDERS.items()
    for model in spec.suggested_models
] + [(provider, spec.suggested_models[0], 429) for provider, spec in PROVIDERS.items()]

EXPECTED = {
    "deepseek": ("api.deepseek.com", "/chat/completions"),
    "openai": ("api.openai.com", "/v1/chat/completions"),
    "anthropic": ("api.anthropic.com", "/v1/messages"),
    "gemini": ("generativelanguage.googleapis.com", "/v1beta/models/"),
    "groq": ("api.groq.com", "/openai/v1/chat/completions"),
    "mistral": ("api.mistral.ai", "/v1/chat/completions"),
    "openrouter": ("openrouter.ai", "/api/v1/chat/completions"),
    "xai": ("api.x.ai", "/v1/chat/completions"),
}


@pytest.mark.parametrize("provider,model,status", SUGGESTIONS)
def test_suggested_model_routes_to_trusted_endpoint(
    monkeypatch: pytest.MonkeyPatch, provider: str, model: str, status: int
) -> None:
    import json

    captured = []

    def body():
        if provider == "anthropic":
            return {
                "id": "msg_mock",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [{"type": "text", "text": "Mock result"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 20, "output_tokens": 3},
            }
        if provider == "gemini":
            return {
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"text": "Mock result"}]},
                        "finishReason": "STOP",
                        "index": 0,
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 20,
                    "candidatesTokenCount": 3,
                    "totalTokenCount": 23,
                },
                "modelVersion": model,
            }
        return {
            "id": "mock-completion",
            "object": "chat.completion",
            "created": 1,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "Mock result"},
                }
            ],
            "usage": {
                "prompt_tokens": 20,
                "completion_tokens": 3,
                "total_tokens": 23,
                **(
                    {"prompt_cache_hit_tokens": 12, "prompt_cache_miss_tokens": 8}
                    if provider == "deepseek"
                    else {}
                ),
            },
        }

    def httpx_send(self, request, **kwargs):
        captured.append((str(request.url), request.content))
        response_body = body() if status == 200 else {"error": {"message": "private detail"}}
        return httpx.Response(status, json=response_body, request=request)

    def requests_send(self, request, **kwargs):
        captured.append((request.url, request.body))
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(
            body() if status == 200 else {"error": {"message": "private detail"}}
        ).encode()
        response.headers["Content-Type"] = "application/json"
        response.request = request
        return response

    original_getaddrinfo = socket.getaddrinfo
    original_connect = socket.socket.connect

    def no_external_dns(host, *args, **kwargs):
        if host not in ("127.0.0.1", "localhost", None):
            pytest.fail(f"Unexpected network access for {host}")
        return original_getaddrinfo(host, *args, **kwargs)

    def no_external_connect(sock, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            pytest.fail("Unexpected external connection")
        return original_connect(sock, address)

    monkeypatch.setattr(socket, "getaddrinfo", no_external_dns)
    monkeypatch.setattr(socket.socket, "connect", no_external_connect)
    monkeypatch.setattr(httpx.Client, "send", httpx_send)
    monkeypatch.setattr(requests.sessions.Session, "send", requests_send)
    # A local test encoding prevents tiktoken from downloading vocabularies.
    # Provider token counts in the response remain the source of usage metrics.
    encoding = tiktoken.Encoding(
        name="test-bytes",
        pat_str=r"(?s).+",
        mergeable_ranks={bytes([value]): value for value in range(256)},
        special_tokens={"<|endoftext|>": 256},
    )
    llm._litellm()
    litellm_main = importlib.import_module("litellm.main")
    monkeypatch.setattr(litellm_main, "_get_encoding", lambda: encoding)
    monkeypatch.setattr(tiktoken, "get_encoding", lambda name: encoding)
    monkeypatch.setattr(
        importlib.import_module("tiktoken.model"), "get_encoding", lambda name: encoding
    )
    if status == 200:
        output, usage = complete(provider, model, "test-only", "Stable instructions", "Input")
        assert output == "Mock result"
        assert usage["input_tokens"] == 20
        assert usage["output_tokens"] == 3
        if provider == "deepseek":
            assert usage["prompt_cache_hit_tokens"] == 12
            assert usage["prompt_cache_miss_tokens"] == 8
    else:
        with pytest.raises(llm.CompletionError, match="rate limit") as error:
            complete(provider, model, "test-only", "Stable instructions", "Input")
        assert "private detail" not in str(error.value)
    assert len(captured) == 1
    url, raw = captured[0]
    parsed = urlsplit(url)
    host, path = EXPECTED[provider]
    assert parsed.hostname == host
    assert parsed.path.startswith(path)
    payload = json.loads(raw)
    if provider != "gemini":
        assert payload["model"] == model
    if provider == "openai" and model.startswith("gpt-5"):
        assert payload.get("max_completion_tokens", payload.get("max_tokens")) == 1024
    if provider == "deepseek" and model == "deepseek-flash":
        assert payload["thinking"] == {"type": "disabled"}
