import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("starting_revision", ["0002_providers", "0003_workflow_versions"])
def test_tool_upgrade_preserves_existing_records(tmp_path, starting_revision):
    database = tmp_path / "existing.db"
    env = os.environ.copy()
    env["PLATFORM_DISABLE_DOTENV"] = "1"
    env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    env["PLATFORM_TEST_DATABASE_URL"] = env["DATABASE_URL"]

    def upgrade(revision):
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
        )

    upgrade(starting_revision)
    now = "2026-01-01 00:00:00"
    definition = json.dumps(
        {
            "version": 1,
            "nodes": [
                {"id": "start", "type": "start"},
                {"id": "agent", "type": "agent"},
                {"id": "approval", "type": "approval"},
                {"id": "save", "type": "save_result"},
                {"id": "end", "type": "end"},
            ],
        }
    )
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            ("w", "Workspace", now, now),
        )
        connection.execute(
            "INSERT INTO agents (id, workspace_id, name, instructions, provider, model, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("a", "w", "Agent", "Instructions", "deepseek", "deepseek-flash", now, now),
        )
        connection.execute(
            "INSERT INTO workflows (id, workspace_id, agent_id, name, definition, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("wf", "w", "a", "Workflow", definition, now, now),
        )
        if starting_revision == "0003_workflow_versions":
            connection.execute(
                "INSERT INTO workflow_versions (workflow_id, version, name, definition, "
                "created_at) VALUES (?, ?, ?, ?, ?)",
                ("wf", 1, "Workflow", definition, now),
            )
    upgrade("head")
    with sqlite3.connect(database) as connection:
        ids, limit = connection.execute(
            "SELECT tool_ids, tool_call_limit FROM agents WHERE id = 'a'"
        ).fetchone()
        assert json.loads(ids) == [] and limit == 5
        assert connection.execute(
            "SELECT definition FROM workflows WHERE id = 'wf'"
        ).fetchone() == (definition,)
        assert connection.execute(
            "SELECT definition FROM workflow_versions WHERE workflow_id = 'wf' AND version = 1"
        ).fetchone() == (definition,)
