from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

import app.credentials as credentials
import app.main as main
from app.db import get_session
from app.models import Agent, Approval, Base, Job, ProviderCredential, Run, RunEvent
from app.services import add_event


@pytest.fixture
def database(tmp_path, monkeypatch) -> Iterator[sessionmaker[Session]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def session_override():
        with factory() as session:
            yield session

    main.app.dependency_overrides[get_session] = session_override
    monkeypatch.setattr(main, "SessionLocal", factory)
    monkeypatch.setattr(credentials, "SessionLocal", factory)
    monkeypatch.setattr(credentials, "KEY_FILE", tmp_path / "protected" / "fernet.key")
    monkeypatch.setattr(
        credentials,
        "environment_key",
        lambda provider: "test-environment-key" if provider == "deepseek" else None,
    )
    credentials.get_fernet.cache_clear()
    yield factory
    credentials.get_fernet.cache_clear()
    main.app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(database) -> Iterator[TestClient]:
    with TestClient(
        main.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
    ) as test_client:
        yield test_client


def make_workflow(client: TestClient) -> tuple[str, str, str]:
    workspace = client.post("/api/workspaces", json={"name": "Research"}).json()
    agent = client.post(
        f"/api/workspaces/{workspace['id']}/agents",
        json={"name": "Analyst", "instructions": "Summarize the input."},
    ).json()
    workflow = client.post(
        f"/api/workspaces/{workspace['id']}/workflows",
        json={"name": "Report", "agent_id": agent["id"]},
    ).json()
    return workspace["id"], agent["id"], workflow["id"]


def test_health_and_persistent_records(client, database):
    assert client.get("/health").json() == {"status": "ok"}
    workspace_id, agent_id, workflow_id = make_workflow(client)
    assert client.get(f"/api/workspaces/{workspace_id}").json()["name"] == "Research"
    assert client.get(f"/api/agents/{agent_id}").json()["model"] == "deepseek-flash"
    assert client.get(f"/api/workflows/{workflow_id}").json()["definition"]["version"] == 1
    with database() as session:
        assert session.get(Run, "missing") is None
    assert client.get("/api/workspaces").json()[0]["id"] == workspace_id


def test_snapshot_and_outbox_are_atomic(client, database):
    workspace_id, agent_id, workflow_id = make_workflow(client)
    response = client.post(f"/api/workflows/{workflow_id}/runs", json={"input": "A report"})
    assert response.status_code == 201
    run_id = response.json()["id"]
    assert response.json()["status"] == "queued"
    assert (
        client.patch(f"/api/agents/{agent_id}", json={"instructions": "Changed"}).status_code == 200
    )
    with database() as session:
        run = session.get(Run, run_id)
        assert run.snapshot["agent"]["instructions"] == "Summarize the input."
        assert session.scalar(select(Job).where(Job.run_id == run_id)).kind == "start"
        assert session.scalar(select(RunEvent).where(RunEvent.run_id == run_id)).sequence == 1
    assert client.get(f"/api/workspaces/{workspace_id}/runs").json()[0]["id"] == run_id


@pytest.mark.parametrize("decision,expected", [("approve", "approved"), ("reject", "rejected")])
def test_approval_is_idempotent_and_replayable(client, database, decision, expected):
    workspace_id, _, workflow_id = make_workflow(client)
    run_id = client.post(f"/api/workflows/{workflow_id}/runs", json={"input": "Hello"}).json()["id"]
    assert (
        client.post(f"/api/runs/{run_id}/approval", json={"decision": decision}).status_code == 409
    )
    with database() as session:
        run = session.get(Run, run_id)
        run.status = "awaiting_approval"
        session.add(Approval(run_id=run_id))
        add_event(session, run, "approval.requested", {})
        session.commit()
    assert len(client.get(f"/api/workspaces/{workspace_id}/approvals").json()) == 1
    url = f"/api/runs/{run_id}/approval"
    response = client.post(url, json={"decision": decision})
    assert response.status_code == 200
    assert response.json()["approvals"][0]["status"] == expected
    assert client.post(url, json={"decision": decision}).status_code == 200
    other = "reject" if decision == "approve" else "approve"
    assert client.post(url, json={"decision": other}).status_code == 409
    assert client.get(f"/api/workspaces/{workspace_id}/approvals").json() == []
    with database() as session:
        jobs = session.scalars(select(Job).where(Job.run_id == run_id)).all()
        assert sorted(job.kind for job in jobs) == ["resume", "start"]
        run = session.get(Run, run_id)
        run.status = "completed" if decision == "approve" else "rejected"
        add_event(session, run, "run.finished", {"status": run.status})
        session.commit()
    events = client.get(f"/api/runs/{run_id}/events", headers={"Last-Event-ID": "2"})
    assert events.status_code == 200
    assert "id: 3\n" in events.text
    assert "id: 4\n" in events.text
    assert "id: 2\n" not in events.text
    assert (
        client.get(f"/api/runs/{run_id}/events", headers={"Last-Event-ID": "-1"}).status_code == 400
    )


def test_validation_and_workspace_ownership(client):
    workspace_id, agent_id, _ = make_workflow(client)
    other = client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
    assert (
        client.post(
            f"/api/workspaces/{other}/workflows", json={"name": "Invalid", "agent_id": agent_id}
        ).status_code
        == 404
    )
    assert client.post("/api/workspaces", json={"name": "  "}).status_code == 422
    assert (
        client.post(
            f"/api/workspaces/{workspace_id}/agents",
            json={"name": "Invalid", "instructions": "test", "model": "https://example.com/model"},
        ).status_code
        == 422
    )
    assert client.patch(f"/api/agents/{agent_id}", json={"model": "demo"}).status_code == 422
    assert client.get("/api/runs/missing").status_code == 404


def test_workspace_credentials_are_encrypted_scoped_and_rotated(client, database):
    workspace_id, _, workflow_id = make_workflow(client)
    other_id = client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
    path = f"/api/workspaces/{workspace_id}/providers/deepseek/credential"
    key = "secret-workspace-key"
    response = client.put(path, json={"api_key": key})
    assert response.status_code == 200
    assert response.json()["source"] == "workspace"
    assert key not in response.text
    with database() as session:
        record = session.scalar(
            select(ProviderCredential).where(ProviderCredential.workspace_id == workspace_id)
        )
        assert key not in record.ciphertext
        reference = credentials.credential_reference(session, workspace_id, "deepseek")
        assert credentials.resolve_credential("deepseek", workspace_id, reference) == key
        with pytest.raises(credentials.CredentialUnavailable):
            credentials.resolve_credential("deepseek", other_id, reference)
    run = client.post(f"/api/workflows/{workflow_id}/runs", json={"input": "Hello"}).json()
    with database() as session:
        snapshot = session.get(Run, run["id"]).snapshot
        assert snapshot["credential_ref"] == reference
        assert snapshot["agent"]["provider"] == "deepseek"
        assert key not in str(snapshot)
    assert client.put(path, json={"api_key": "rotated-key"}).status_code == 200
    with pytest.raises(credentials.CredentialUnavailable):
        credentials.resolve_credential("deepseek", workspace_id, reference)
    assert client.delete(path).json()["source"] == "environment"
    with pytest.raises(credentials.CredentialUnavailable):
        credentials.resolve_credential("deepseek", workspace_id, reference)
    other = client.get(f"/api/workspaces/{other_id}/providers").json()
    assert next(p for p in other if p["provider"] == "deepseek")["source"] == "environment"


def test_credentials_never_echo_and_local_access_only(client, database):
    workspace_id = client.post("/api/workspaces", json={"name": "Private"}).json()["id"]
    path = f"/api/workspaces/{workspace_id}/providers/openai/credential"
    secret = "secret-must-not-appear"
    for body in (
        {"api_key": [secret]},
        {"api_key": secret, secret: "unexpected"},
        {"api_key": secret + " invalid"},
    ):
        response = client.put(path, json=body)
        assert response.status_code == 422
        assert secret not in response.text
    response = client.put(
        path, content='{"api_key":"' + secret, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert secret not in response.text
    with TestClient(main.app, base_url="http://127.0.0.1", client=("203.0.113.1", 50000)) as remote:
        assert remote.get("/api/providers").status_code == 403
    assert client.get("/api/providers", headers={"host": "attacker.example"}).status_code == 403


def test_legacy_agent_requires_explicit_selection(client, database):
    _, agent_id, workflow_id = make_workflow(client)
    with database() as session:
        agent = session.get(Agent, agent_id)
        agent.provider = None
        agent.model = "old-model"
        session.commit()
    assert (
        client.post(f"/api/workflows/{workflow_id}/runs", json={"input": "Hello"}).status_code
        == 409
    )
    assert client.patch(f"/api/agents/{agent_id}", json={"provider": "deepseek"}).status_code == 422
    response = client.patch(
        f"/api/agents/{agent_id}", json={"provider": "deepseek", "model": "deepseek-flash"}
    )
    assert response.status_code == 200
    assert response.json()["provider"] == "deepseek"


def test_provider_default_and_custom_model_validation(client):
    workspace_id = client.post("/api/workspaces", json={"name": "Models"}).json()["id"]
    path = f"/api/workspaces/{workspace_id}/agents"
    response = client.post(
        path, json={"name": "Agent", "instructions": "Test", "provider": "openai"}
    )
    assert response.status_code == 201
    assert response.json()["model"] == "gpt-5-mini"
    response = client.post(
        path,
        json={
            "name": "Custom",
            "instructions": "Test",
            "provider": "openrouter",
            "model": "vendor/custom",
        },
    )
    assert response.status_code == 201
    assert response.json()["model"] == "vendor/custom"
    response = client.post(
        path,
        json={
            "name": "Invalid",
            "instructions": "Test",
            "provider": "openrouter",
            "model": "../secret",
        },
    )
    assert response.status_code == 422
