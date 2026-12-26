import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_composio_migration_preserves_legacy_connections(tmp_path):
    database = tmp_path / "legacy.db"
    env = os.environ.copy()
    env["PLATFORM_DISABLE_DOTENV"] = "1"
    env["DATABASE_URL"] = f"sqlite:///{database.as_posix()}"
    env["PLATFORM_TEST_DATABASE_URL"] = env["DATABASE_URL"]

    def migrate(revision):
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
        )

    migrate("0010_curated_oauth")
    now = "2026-01-01 00:00:00"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            ("w", "Workspace", now, now),
        )
        connection.execute(
            "INSERT INTO tool_connections "
            "(id, workspace_id, name, server_key, server_fingerprint, ciphertext, tools, "
            "auth_type, oauth_status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "c",
                "w",
                "Legacy",
                "old",
                "fingerprint",
                "encrypted",
                "[]",
                "oauth",
                "connected",
                now,
                now,
            ),
        )
        connection.execute(
            "INSERT INTO oauth_grants "
            "(connection_id, config_fingerprint, ciphertext, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("c", "fingerprint", "encrypted-grant", now, now),
        )

    migrate("head")
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT server_key, ciphertext, auth_type, oauth_status, composio_account_id "
            "FROM tool_connections WHERE id = 'c'"
        ).fetchone()
        assert row == ("old", "encrypted", "oauth", "connected", None)
        assert connection.execute(
            "SELECT ciphertext FROM oauth_grants WHERE connection_id = 'c'"
        ).fetchone() == ("encrypted-grant",)
