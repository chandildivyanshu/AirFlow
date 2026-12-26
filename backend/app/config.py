import os
import re
from functools import lru_cache
from urllib.parse import quote, urlencode

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

_ROUTING_QUERY_KEYS = {
    "host",
    "hostaddr",
    "port",
    "user",
    "password",
    "dbname",
    "database",
    "service",
    "servicefile",
    "passfile",
}


def _render_postgres_url(url: URL, driver: str) -> str:
    # SQLAlchemy's display renderer leaves spaces and '+' unescaped in credentials.
    # libpq needs percent-encoded URI components.
    auth = ""
    if url.username is not None:
        auth = quote(url.username, safe="")
        if url.password is not None:
            auth += ":" + quote(url.password, safe="")
        auth += "@"
    host = url.host or ""
    if ":" in host:
        host = f"[{host}]"
    if url.port is not None:
        host += f":{url.port}"
    database = quote(url.database or "", safe="")
    query = urlencode(dict(url.query), doseq=True, quote_via=quote)
    return f"{driver}://{auth}{host}/{database}" + (f"?{query}" if query else "")


def normalize_database_url(value: str, *, allow_test_database: bool = False) -> str:
    """Normalize a direct PostgreSQL URL without exposing its credentials."""
    try:
        if not isinstance(value, str) or not value or value != value.strip():
            raise ValueError
        # SQLite paths on Windows may contain literal '#' in test directories.
        if allow_test_database and value.startswith("sqlite:"):
            return value
        if re.search(r"%(?![0-9A-Fa-f]{2})", value) or "#" in value:
            raise ValueError
        url = make_url(value)
        if url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
            raise ValueError
        if (
            not url.host
            or not url.database
            or any(character.isspace() or character in ",/?#@" for character in url.host)
        ):
            raise ValueError
        if _ROUTING_QUERY_KEYS.intersection(key.lower() for key in url.query):
            raise ValueError
        host = url.host.lower().rstrip(".")
        if (
            allow_test_database
            and host in {"127.0.0.1", "::1"}
            and (url.database.startswith("test_") or url.database.endswith("_test"))
        ):
            return _render_postgres_url(url, "postgresql+psycopg")
        if not host.endswith((".neon.tech", ".neon.build")):
            raise ValueError
        endpoint = host.split(".", 1)[0]
        if not endpoint.startswith("ep-") or endpoint.endswith("-pooler"):
            raise ValueError
        if not url.username or not url.password:
            raise ValueError
        if url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            raise ValueError
        return _render_postgres_url(url, "postgresql+psycopg")
    except (ArgumentError, TypeError, ValueError):
        raise ValueError(
            "Use a direct Neon PostgreSQL URL with a non-pooler host and "
            "sslmode=require, verify-ca, or verify-full."
        ) from None


def postgres_conn_uri(database_url: str) -> str:
    """Return a libpq URI for LangGraph while preserving SSL options and escaping."""
    return _render_postgres_url(make_url(database_url), "postgresql")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None if os.environ.get("PLATFORM_DISABLE_DOTENV") == "1" else ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: str = Field(repr=False)
    deepseek_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    mistral_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    xai_api_key: SecretStr | None = None
    composio_api_key: SecretStr | None = None
    frontend_url: str = Field(
        default="http://localhost:3000", validation_alias="AIRFLOW_FRONTEND_URL"
    )
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("database_url", mode="before")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        test_url = os.environ.get("PLATFORM_TEST_DATABASE_URL")
        allow_test = os.environ.get("PLATFORM_DISABLE_DOTENV") == "1" and value == test_url
        return normalize_database_url(value, allow_test_database=allow_test)


@lru_cache
def get_settings() -> Settings:
    return Settings()
