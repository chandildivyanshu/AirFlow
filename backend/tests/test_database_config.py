from urllib.parse import quote

import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError

from app.config import (
    Settings,
    normalize_database_url,
    postgres_conn_uri,
)


def test_neon_direct_url_preserves_credentials_and_ssl():
    password = "p@ss:/%# +"
    username = "user@name"
    raw = (
        f"postgresql://{quote(username, safe='')}:{quote(password, safe='')}"
        "@ep-test-123.us-east-2.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require"
    )
    normalized = normalize_database_url(raw)
    assert normalized.startswith("postgresql+psycopg://")
    parsed = conninfo_to_dict(postgres_conn_uri(normalized))
    assert parsed["user"] == username
    assert parsed["password"] == password
    assert parsed["sslmode"] == "require"
    assert parsed["channel_binding"] == "require"


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://user:secret@ep-test-pooler.us-east-2.aws.neon.tech/db?sslmode=require",
        "postgresql://user:secret@ep-test.us-east-2.aws.neon.tech/db",
        "postgresql://user:secret@ep-test.us-east-2.aws.neon.tech/db?sslmode=disable",
        "postgresql://user:secret@ep-test.us-east-2.aws.neon.tech/db?sslmode=require&host=other",
        "postgresql://user:bad%escape@ep-test.us-east-2.aws.neon.tech/db?sslmode=require",
        "https://user:secret@ep-test.us-east-2.aws.neon.tech/db",
        "postgresql://user:secret@127.0.0.1:55432/db",
        "postgresql://user:secret@db.example/db?sslmode=require",
        "sqlite:///example.db",
    ],
)
def test_invalid_neon_urls_do_not_expose_secrets(url):
    with pytest.raises(ValidationError) as caught:
        Settings(database_url=url, _env_file=None)
    assert "secret" not in str(caught.value)
    assert "bad%escape" not in str(caught.value)


def test_settings_environment_precedes_dotenv(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "DATABASE_URL=postgresql://fileuser:pass@ep-file.aws.neon.tech/filedb?sslmode=require\n"
    )
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://envuser:pass@ep-env.aws.neon.tech/envdb?sslmode=require"
    )
    settings = Settings(_env_file=dotenv)
    assert "/envdb" in settings.database_url
    assert "pass" not in repr(settings)


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PLATFORM_TEST_DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_test_database_requires_explicit_matching_loopback_url(monkeypatch):
    local = "postgresql://test:secret@127.0.0.1:5432/isolated_test"
    monkeypatch.setenv("PLATFORM_DISABLE_DOTENV", "1")
    monkeypatch.setenv("PLATFORM_TEST_DATABASE_URL", local)
    assert Settings(database_url=local, _env_file=None).database_url.startswith(
        "postgresql+psycopg://"
    )
    with pytest.raises(ValidationError):
        Settings(database_url=local.replace("127.0.0.1", "db.example"), _env_file=None)
    monkeypatch.delenv("PLATFORM_DISABLE_DOTENV")
    with pytest.raises(ValidationError):
        Settings(database_url=local, _env_file=None)
