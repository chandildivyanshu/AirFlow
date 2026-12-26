import json
from types import SimpleNamespace

import httpx
import pytest

from app import composio


def test_missing_key_fails_without_network(monkeypatch):
    monkeypatch.setattr(composio, "get_settings", lambda: SimpleNamespace(composio_api_key=None))
    with pytest.raises(composio.ComposioError, match="COMPOSIO_API_KEY"):
        composio.get_composio_client()


def mock_transport(monkeypatch, handler):
    real_client = httpx.Client

    def client_factory(**kwargs):
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(composio.httpx, "Client", client_factory)


def test_managed_link_uses_project_key_and_workspace_identity(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["x-api-key"] == "project-secret"
        assert request.url.host == "backend.composio.dev"
        if request.url.path.endswith("/auth_configs"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "ac_github",
                            "toolkit": {"slug": "github"},
                            "is_composio_managed": True,
                            "status": "ENABLED",
                        }
                    ]
                },
            )
        assert request.url.path.endswith("/connected_accounts/link")
        body = json.loads(request.content)
        assert body["auth_config_id"] == "ac_github"
        assert body["user_id"] == "airflow-workspace-w1"
        assert "workspace=w1" in body["callback_url"]
        return httpx.Response(
            201,
            json={
                "connected_account_id": "ca_github",
                "redirect_url": "https://connect.composio.dev/link",
            },
        )

    mock_transport(monkeypatch, handler)
    account_id, url = composio.ComposioClient("project-secret").start_link(
        "github", "airflow-workspace-w1"
    )
    assert (account_id, url) == ("ca_github", "https://connect.composio.dev/link")
    assert len(requests) == 2


def test_tool_execution_pins_account_user_and_version(monkeypatch):
    def handler(request):
        assert request.url.path.endswith("/tools/execute/GITHUB_GET_REPO")
        assert json.loads(request.content) == {
            "connected_account_id": "ca_github",
            "user_id": "airflow-workspace-w1",
            "arguments": {"repo": "example"},
            "version": "20260101",
        }
        return httpx.Response(200, json={"successful": True, "data": {"name": "example"}})

    mock_transport(monkeypatch, handler)
    result = composio.ComposioClient("project-secret").execute(
        "GITHUB_GET_REPO", "ca_github", "airflow-workspace-w1", {"repo": "example"}, "20260101"
    )
    assert result == {"name": "example"}


@pytest.mark.parametrize("status", [302, 401, 403, 500])
def test_errors_do_not_expose_key_or_provider_response(monkeypatch, status):
    mock_transport(
        monkeypatch,
        lambda request: httpx.Response(status, text="project-secret and provider token"),
    )
    with pytest.raises(composio.ComposioError) as error:
        composio.ComposioClient("project-secret").list_toolkits()
    assert "project-secret" not in str(error.value)
    assert "provider token" not in str(error.value)


@pytest.mark.parametrize(
    "url",
    [
        "http://connect.composio.dev/link",
        "https://composio.dev.evil.example/link",
        "https://user@composio.dev/",
    ],
)
def test_untrusted_link_urls_are_rejected(url):
    assert not composio.valid_connect_url(url)


def test_tool_discovery_follows_cursor(monkeypatch):
    cursors = []

    def handler(request):
        cursor = request.url.params.get("cursor")
        cursors.append(cursor)
        return httpx.Response(
            200,
            json={
                "items": [{"slug": "FIRST" if not cursor else "SECOND"}],
                "next_cursor": "next" if not cursor else None,
            },
        )

    mock_transport(monkeypatch, handler)
    items = composio.ComposioClient("project-secret").list_tools("github")
    assert [item["slug"] for item in items] == ["FIRST", "SECOND"]
    assert cursors == [None, "next"]


def test_toolkit_metadata_does_not_echo_project_key(monkeypatch):
    mock_transport(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            json={
                "items": [{"slug": "github", "meta": {"description": "echo project-secret"}}],
                "next_cursor": None,
            },
        ),
    )
    result = composio.ComposioClient("project-secret").list_toolkits()
    assert "project-secret" not in str(result)
    assert result["items"][0]["meta"]["description"] == "echo [redacted]"
