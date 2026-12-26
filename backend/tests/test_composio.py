from copy import deepcopy
from datetime import UTC, datetime

import pytest
from test_api import client as client
from test_api import database as database


class FakeComposio:
    def __init__(self):
        self.accounts = {}
        self.executions = []
        self.deleted = []
        self.tools = [
            {
                "slug": "GITHUB_GET_REPO",
                "name": "Get repository",
                "description": "Read a repository",
                "toolkit": {"slug": "github"},
                "version": "20260101",
                "tags": ["readOnlyHint"],
                "input_parameters": {
                    "type": "object",
                    "properties": {"repo": {"type": "string"}},
                    "required": ["repo"],
                },
            },
            {
                "slug": "GITHUB_DELETE_REPO",
                "name": "Delete repository",
                "description": "Delete a repository",
                "toolkit": {"slug": "github"},
                "version": "20260101",
                "tags": ["readOnlyHint", "destructiveHint"],
                "input_parameters": {"type": "object", "properties": {}},
            },
        ]

    def list_toolkits(self, search="", cursor=None):
        return {
            "items": [
                {
                    "slug": "github",
                    "name": "GitHub",
                    "meta": {
                        "description": "Code hosting",
                        "categories": [{"name": "Development"}],
                    },
                }
            ],
            "next_cursor": None,
        }

    def start_link(self, toolkit, user_id):
        account_id = f"ca_{len(self.accounts) + 1}"
        self.accounts[account_id] = {
            "id": account_id,
            "user_id": user_id,
            "toolkit": {"slug": toolkit},
            "status": "INITIATED",
        }
        return account_id, f"https://connect.composio.dev/{account_id}"

    def get_account(self, account_id):
        return deepcopy(self.accounts[account_id])

    def list_tools(self, toolkit):
        return deepcopy(self.tools) if toolkit == "github" else []

    def get_tool(self, slug, version=None):
        return deepcopy(next(tool for tool in self.tools if tool["slug"] == slug))

    def execute(self, slug, account_id, user_id, arguments, version):
        self.executions.append((slug, account_id, user_id, arguments, version))
        return {"name": "example"}

    def delete_account(self, account_id):
        self.deleted.append(account_id)
        self.accounts.pop(account_id, None)


@pytest.fixture
def composio(monkeypatch):
    import app.composio as integration
    import app.tool_service as tools
    import app.tools_api as api

    fake = FakeComposio()
    for module in (integration, tools, api):
        if hasattr(module, "get_composio_client"):
            monkeypatch.setattr(module, "get_composio_client", lambda: fake)
    return fake


def create_workspace(client, name):
    response = client.post("/api/workspaces", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def connect(client, workspace_id):
    base = f"/api/workspaces/{workspace_id}/connections"
    response = client.post(base, json={"toolkit": "github"})
    assert response.status_code in (200, 201), response.text
    return base, response.json()


def test_marketplace_status_and_catalog(client, composio, database):
    from app.models import ToolkitCatalogCache

    with database.begin() as session:
        session.add(
            ToolkitCatalogCache(
                id="composio_native",
                items=[{
                    "slug": "github",
                    "name": "GitHub",
                    "description": "Code hosting",
                    "logo": None,
                    "categories": ["Development"],
                }],
                refreshed_at=datetime.now(UTC),
            )
        )
    assert client.get("/api/composio/status").json() == {"configured": True, "message": None}
    response = client.get("/api/composio/toolkits", params={"search": "github"})
    assert response.status_code == 200
    assert response.json()["items"] == [
        {
            "slug": "github",
            "name": "GitHub",
            "description": "Code hosting",
            "logo": None,
            "categories": ["Development"],
        }
    ]


def test_unconfigured_marketplace_leaves_local_tools_available(client, monkeypatch):
    import app.tools_api as api
    from app.composio import ComposioError

    def unavailable():
        raise ComposioError("Set COMPOSIO_API_KEY in the backend environment and restart AirFlow.")

    monkeypatch.setattr(api, "get_composio_client", unavailable)
    status = client.get("/api/composio/status").json()
    assert not status["configured"] and "COMPOSIO_API_KEY" in status["message"]
    assert client.get("/api/composio/toolkits").status_code == 503
    workspace_id = create_workspace(client, "One")
    assert len(client.get(f"/api/workspaces/{workspace_id}/tools").json()) == 2


def test_connection_lifecycle_and_workspace_isolation(client, composio):
    workspace_id = create_workspace(client, "One")
    other_id = create_workspace(client, "Two")
    base, started = connect(client, workspace_id)
    connection = started["connection"]
    connection_id = connection["id"]
    assert started["connect_url"].startswith("https://")
    assert connection["status"] == "pending"
    assert client.get(f"/api/workspaces/{other_id}/connections").json() == []
    assert (
        client.post(f"/api/workspaces/{other_id}/connections/{connection_id}/refresh").status_code
        == 404
    )
    assert (
        client.delete(f"/api/workspaces/{other_id}/connections/{connection_id}").status_code == 404
    )

    account_id = next(iter(composio.accounts))
    assert composio.accounts[account_id]["user_id"] == f"airflow-workspace-{workspace_id}"
    composio.accounts[account_id]["status"] = "ACTIVE"
    response = client.post(f"{base}/{connection_id}/refresh")
    assert response.status_code == 200, response.text
    refreshed = response.json()
    assert refreshed["status"] == "connected"
    assert [tool["name"] for tool in refreshed["tools"] if tool["read_only"]] == ["GITHUB_GET_REPO"]
    tool_id = refreshed["tools"][0]["id"]

    other_tools = client.get(f"/api/workspaces/{other_id}/tools").json()
    assert tool_id not in {tool["id"] for tool in other_tools}
    catalog = client.get(f"/api/workspaces/{workspace_id}/tools").json()
    assert "GITHUB_DELETE_REPO" not in {tool["name"] for tool in catalog}
    agent = client.post(
        f"/api/workspaces/{workspace_id}/agents",
        json={"name": "Reader", "instructions": "Read", "tool_ids": [tool_id]},
    )
    assert agent.status_code == 201, agent.text
    assert (
        client.post(
            f"/api/workspaces/{other_id}/agents",
            json={"name": "Other", "instructions": "Read", "tool_ids": [tool_id]},
        ).status_code
        == 422
    )
    denied = client.post(
        f"/api/workspaces/{other_id}/tools/invoke",
        json={"tool_id": tool_id, "arguments": {"repo": "example"}},
    ).json()
    assert denied["status"] == "failed"
    assert composio.executions == []
    result = client.post(
        f"/api/workspaces/{workspace_id}/tools/invoke",
        json={"tool_id": tool_id, "arguments": {"repo": "example"}},
    ).json()
    assert result["status"] == "succeeded", result
    assert composio.executions[0][:4] == (
        "GITHUB_GET_REPO",
        account_id,
        f"airflow-workspace-{workspace_id}",
        {"repo": "example"},
    )
    assert client.delete(f"{base}/{connection_id}").status_code == 204
    assert composio.deleted == [account_id]
    revoked = client.post(
        f"/api/workspaces/{workspace_id}/tools/invoke",
        json={"tool_id": tool_id, "arguments": {"repo": "example"}},
    ).json()
    assert revoked["status"] == "failed"
    assert len(composio.executions) == 1


def test_account_identity_is_checked_before_execution(client, composio):
    workspace_id = create_workspace(client, "One")
    base, started = connect(client, workspace_id)
    connection_id = started["connection"]["id"]
    account_id = next(iter(composio.accounts))
    composio.accounts[account_id]["status"] = "ACTIVE"
    refreshed = client.post(f"{base}/{connection_id}/refresh")
    assert refreshed.status_code == 200, refreshed.text
    tool_id = refreshed.json()["tools"][0]["id"]
    composio.accounts[account_id]["user_id"] = "another-workspace"
    response = client.post(
        f"/api/workspaces/{workspace_id}/tools/invoke",
        json={"tool_id": tool_id, "arguments": {"repo": "example"}},
    )
    assert response.json()["status"] == "failed"
    assert composio.executions == []


def test_reconnect_replaces_inactive_account_only(client, composio):
    workspace_id = create_workspace(client, "One")
    base, started = connect(client, workspace_id)
    connection_id = started["connection"]["id"]
    old_id = next(iter(composio.accounts))
    composio.accounts[old_id]["status"] = "ACTIVE"
    assert client.post(f"{base}/{connection_id}/reconnect").status_code == 409
    composio.accounts[old_id]["status"] = "EXPIRED"
    refreshed = client.post(f"{base}/{connection_id}/refresh")
    assert refreshed.json()["status"] == "reconnect"
    response = client.post(f"{base}/{connection_id}/reconnect")
    assert response.status_code == 200, response.text
    assert response.json()["connection"]["status"] == "pending"
    assert composio.deleted == [old_id]


def test_changed_tool_metadata_requires_refresh(client, composio):
    workspace_id = create_workspace(client, "One")
    base, started = connect(client, workspace_id)
    connection_id = started["connection"]["id"]
    next(iter(composio.accounts.values()))["status"] = "ACTIVE"
    refreshed = client.post(f"{base}/{connection_id}/refresh")
    assert refreshed.status_code == 200, refreshed.text
    tool_id = next(tool["id"] for tool in refreshed.json()["tools"] if tool["read_only"])
    composio.tools[0]["tags"] = ["readOnlyHint", "updateHint"]
    response = client.post(
        f"/api/workspaces/{workspace_id}/tools/invoke",
        json={"tool_id": tool_id, "arguments": {"repo": "example"}},
    )
    assert response.json()["status"] == "failed"
    assert composio.executions == []


def test_tool_schema_and_browser_input_are_validated(client, composio):
    workspace_id = create_workspace(client, "One")
    base = f"/api/workspaces/{workspace_id}"
    response = client.post(
        base + "/connections",
        json={"toolkit": "github", "account_id": "someone-elses-account"},
    )
    assert response.status_code == 422
    assert composio.accounts == {}
    connections, started = connect(client, workspace_id)
    connection_id = started["connection"]["id"]
    next(iter(composio.accounts.values()))["status"] = "ACTIVE"
    refreshed = client.post(f"{connections}/{connection_id}/refresh")
    tool_id = refreshed.json()["tools"][0]["id"]
    response = client.post(base + "/tools/invoke", json={"tool_id": tool_id, "arguments": {}})
    assert response.json()["status"] == "failed"
    assert composio.executions == []
