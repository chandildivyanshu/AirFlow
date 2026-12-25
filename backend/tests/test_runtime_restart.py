"""Opt-in PostgreSQL/HTTP restart smoke test.

Set RUN_POSTGRES_SMOKE=1 and TEST_DATABASE_URL to a disposable PostgreSQL
database on a loopback IP address with a name beginning with test_ or ending in _test.
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

BACKEND = Path(__file__).resolve().parents[1]


def validate_test_database_url(value: str | None) -> str:
    """Reject remote, production-looking and implicitly rerouted database URLs."""
    try:
        if not value or value != value.strip() or "?" in value or "#" in value:
            raise ValueError
        if re.search(r"%(?![0-9A-Fa-f]{2})", value):
            raise ValueError
        url = make_url(value)
        if (
            url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}
            or url.host not in {"127.0.0.1", "::1"}
            or not url.username
            or not url.password
            or not url.database
            or len(url.database) > 63
            or not re.fullmatch(r"(?:test_[A-Za-z0-9_]+|[A-Za-z0-9_]+_test)", url.database)
            or url.query
        ):
            raise ValueError
        return value
    except (ArgumentError, TypeError, ValueError):
        raise ValueError(
            "TEST_DATABASE_URL must name a disposable loopback PostgreSQL database "
            "with a test_ prefix or _test suffix and no query options."
        ) from None


@pytest.mark.parametrize(
    "url",
    [
        None,
        "postgresql://user:password@project.neon.tech/app_test",
        "postgresql://user:password@127.0.0.1/production",
        "postgresql://user:password@127.0.0.1/app_test?host=project.neon.tech",
        "postgresql://user:password@localhost/app_test",
        "sqlite:///app_test",
    ],
)
def test_restart_database_guard_rejects_unsafe_urls(url: str | None) -> None:
    with pytest.raises(ValueError, match="disposable loopback PostgreSQL"):
        validate_test_database_url(url)


def test_restart_database_guard_accepts_disposable_url() -> None:
    url = "postgresql+psycopg://test:password@127.0.0.1:5432/agent_platform_test"
    assert validate_test_database_url(url) == url


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.kill()
    process.wait(timeout=20)


def wait_until(check, timeout: float, description: str, log: Path) -> Any:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except (httpx.HTTPError, OSError) as exc:
            last_error = str(exc)
        time.sleep(0.3)
    tail = log.read_text(encoding="utf-8", errors="replace")[-6000:] if log.exists() else ""
    pytest.fail(f"Timed out waiting for {description}. {last_error}\n{tail}")


@pytest.mark.skipif(
    os.environ.get("RUN_POSTGRES_SMOKE") != "1",
    reason="Set RUN_POSTGRES_SMOKE=1 and TEST_DATABASE_URL for the restart smoke test",
)
def test_restart_approval_rejection_and_replay(tmp_path: Path) -> None:
    env = os.environ.copy()
    pg_url = validate_test_database_url(env.get("TEST_DATABASE_URL"))
    # Prevent libpq environment variables from overriding the explicit test connection.
    for name in list(env):
        if name.upper().startswith("PG"):
            env.pop(name)
    env["DATABASE_URL"] = pg_url
    env["PLATFORM_TEST_DATABASE_URL"] = pg_url
    env["PLATFORM_DISABLE_DOTENV"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    # Run subprocesses outside backend so the developer's .env is never loaded.
    env["PYTHONPATH"] = str(BACKEND)
    for name in (
        "DEEPSEEK_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "MISTRAL_API_KEY",
        "OPENROUTER_API_KEY",
        "XAI_API_KEY",
    ):
        env.pop(name, None)
    env["DEEPSEEK_API_KEY"] = "smoke-test-only"
    env["LANGSMITH_TRACING"] = "false"
    env["LANGCHAIN_TRACING_V2"] = "false"
    api_port = free_port()
    base = f"http://127.0.0.1:{api_port}"
    log = tmp_path / "process.log"
    processes: list[subprocess.Popen[bytes]] = []

    def start_processes() -> None:
        with log.open("ab") as output:
            for args in (
                ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
                [str(BACKEND / "tests" / "smoke_worker.py")],
            ):
                processes.append(
                    subprocess.Popen(
                        [sys.executable, *args],
                        cwd=tmp_path,
                        env=env,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                    )
                )
        wait_until(lambda: httpx.get(f"{base}/health", timeout=2).is_success, 90, "API health", log)

    def post(path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = httpx.post(f"{base}{path}", json=body, timeout=10)
        response.raise_for_status()
        return response.json()

    def wait_for_run(run_id: str, status: str) -> dict[str, Any]:
        def check():
            response = httpx.get(f"{base}/api/runs/{run_id}", timeout=3)
            response.raise_for_status()
            run = response.json()
            if run["status"] == "failed":
                pytest.fail(
                    f"Run failed: {run['error']}\n{log.read_text(errors='replace')[-6000:]}"
                )
            return run if run["status"] == status else None

        return wait_until(check, 90, f"run {run_id} to become {status}", log)

    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                str(BACKEND / "alembic.ini"),
                "upgrade",
                "head",
            ],
            cwd=tmp_path,
            env=env,
            check=True,
            timeout=90,
        )
        start_processes()
        workspace = post("/api/workspaces", {"name": "Restart smoke"})
        wid = workspace["id"]
        agent = post(
            f"/api/workspaces/{wid}/agents",
            {
                "name": "Mock agent",
                "instructions": "Write a report",
                "provider": "deepseek",
                "model": "deepseek-flash",
            },
        )
        workflow = post(
            f"/api/workspaces/{wid}/workflows",
            {"name": "Report", "agent_id": agent["id"]},
        )
        run_ids = []
        for prompt in ("Approved report", "Rejected report"):
            run = post(f"/api/workflows/{workflow['id']}/runs", {"input": prompt})
            run_ids.append(run["id"])
            waiting = wait_for_run(run["id"], "awaiting_approval")
            assert waiting["output"] == f"Mock result: {prompt}"
            assert waiting["usage"]["total_tokens"] > 0
            assert len(waiting["approvals"]) == 1
            assert not waiting["tool_operations"]

        # Both processes really die while the graph is interrupted.
        for process in processes:
            stop_process(process)
        processes.clear()
        start_processes()
        for run_id in run_ids:
            assert wait_for_run(run_id, "awaiting_approval")["approvals"][0]["status"] == "pending"

        approved_id, rejected_id = run_ids
        with ThreadPoolExecutor(max_workers=4) as executor:
            responses = list(
                executor.map(
                    lambda _: httpx.post(
                        f"{base}/api/runs/{approved_id}/approval",
                        json={"decision": "approve"},
                        timeout=15,
                    ),
                    range(4),
                )
            )
        assert all(response.status_code == 200 for response in responses)
        post(f"/api/runs/{rejected_id}/approval", {"decision": "reject"})
        approved = wait_for_run(approved_id, "completed")
        rejected = wait_for_run(rejected_id, "rejected")
        assert len(approved["tool_operations"]) == 1
        assert not rejected["tool_operations"]
        conflict = httpx.post(
            f"{base}/api/runs/{approved_id}/approval", json={"decision": "reject"}, timeout=10
        )
        assert conflict.status_code == 409
        results = httpx.get(f"{base}/api/workspaces/{wid}/results", timeout=10).json()
        assert len(results) == 1 and results[0]["content"] == "Mock result: Approved report"

        # Terminal streams close and can replay from the last received event ID.
        stream = httpx.get(f"{base}/api/runs/{approved_id}/events", timeout=15)
        stream.raise_for_status()
        events = [
            json.loads(line.removeprefix("data: "))
            for line in stream.text.splitlines()
            if line.startswith("data: ")
        ]
        assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
        assert events[-1]["type"] == "run.completed"
        cursor = events[len(events) // 2]["sequence"]
        replay = httpx.get(
            f"{base}/api/runs/{approved_id}/events",
            headers={"Last-Event-ID": str(cursor)},
            timeout=15,
        )
        replay.raise_for_status()
        replayed = [
            json.loads(line.removeprefix("data: "))
            for line in replay.text.splitlines()
            if line.startswith("data: ")
        ]
        assert [event["sequence"] for event in replayed] == list(range(cursor + 1, len(events) + 1))
    finally:
        for process in processes:
            stop_process(process)
