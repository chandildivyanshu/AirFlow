import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_provider_migration_preserves_existing_runs(tmp_path):
    database = tmp_path / "legacy.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    env["PLATFORM_TEST_DATABASE_URL"] = env["DATABASE_URL"]

    def migrate(revision: str) -> None:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
        )

    migrate("0001_v1")
    now = "2026-01-01 00:00:00"
    snapshot = json.dumps({"agent": {"model": "deepseek-flash"}})
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO workspaces VALUES (?, ?, ?, ?)", ("w", "Workspace", now, now)
        )
        connection.executemany(
            "INSERT INTO agents (id, workspace_id, name, instructions, model, "
            "created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                ("a", "w", "DeepSeek", "Instructions", "deepseek-flash", now, now),
                ("b", "w", "Legacy", "Instructions", "old-model", now, now),
            ],
        )
        connection.execute(
            "INSERT INTO workflows (id, workspace_id, agent_id, name, definition, "
            "created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("wf", "w", "a", "Workflow", "{}", now, now),
        )
        connection.execute(
            "INSERT INTO runs (id, workspace_id, workflow_id, thread_id, snapshot, input, status, "
            "usage, event_seq, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("r", "w", "wf", "r", snapshot, "Hello", "completed", "{}", 0, now, now),
        )
    migrate("head")
    with sqlite3.connect(database) as connection:
        assert dict(connection.execute("SELECT id, provider FROM agents")) == {
            "a": "deepseek",
            "b": None,
        }
        assert (
            connection.execute("SELECT snapshot FROM runs WHERE id = 'r'").fetchone()[0] == snapshot
        )
