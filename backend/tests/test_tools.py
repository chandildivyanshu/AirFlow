import json

from sqlalchemy import select
from test_api import client as client
from test_api import database as database
from test_api import make_workflow

from app.models import ToolInvocation


def workspace(client, name="Workspace"):
    response = client.post("/api/workspaces", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def test_builtin_playground_and_sanitized_history(client, database):
    ws = workspace(client)
    base = f"/api/workspaces/{ws}"
    catalog = client.get(base + "/tools").json()
    assert {item["id"] for item in catalog} == {"format_json", "text_statistics"}
    result = client.post(
        base + "/tools/invoke",
        json={"tool_id": "text_statistics", "arguments": {"text": "hello world\nagain"}},
    ).json()
    assert result["status"] == "succeeded"
    assert result["output"] == {"characters": 17, "words": 3, "lines": 2}
    bad = client.post(
        base + "/tools/invoke",
        json={"tool_id": "text_statistics", "arguments": {"text": {"api_key": "secret-value"}}},
    ).json()
    assert bad["status"] == "failed"
    assert "secret-value" not in json.dumps(bad)
    client.post(base + "/tools/invoke", json={"tool_id": "secret-value", "arguments": {}})
    history = client.get(base + "/tools/history").json()
    assert len(history) == 3
    assert all(item["output"] is None for item in history)
    assert "secret-value" not in json.dumps(history)
    with database() as session:
        assert len(session.scalars(select(ToolInvocation)).all()) == 3


def test_workflow_and_run_responses_include_versioned_views(client, database):
    ws, agent_id, workflow_id = make_workflow(client)
    workflow = client.get(f"/api/workflows/{workflow_id}").json()
    assert workflow["published_version"] == 1
    assert workflow["draft_definition"]["version"] == 2
    assert len(workflow["layout"]) == len(workflow["draft_definition"]["nodes"])
    assert client.get(f"/api/workspaces/{ws}/workflows").json()[0] == workflow
    run = client.post(f"/api/workflows/{workflow_id}/runs", json={"input": "Hello"}).json()
    assert run["workflow_version"] == 1
    assert run["workflow_definition"] == workflow["definition"]
    restored = client.get(f"/api/runs/{run['id']}").json()
    assert restored["workflow_definition"] == run["workflow_definition"]
    assert restored["workflow_version"] == run["workflow_version"]
    assert restored["status"] == run["status"]
    assert client.get(f"/api/agents/{agent_id}").json()["tool_call_limit"] == 5
