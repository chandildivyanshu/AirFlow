from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from test_api import client as client
from test_api import database as database

from app import composio_catalog as catalog
from app.composio import ComposioError
from app.models import ToolkitCatalogCache


def toolkit(index):
    return {
        "slug": f"app_{index:03}",
        "name": f"App {index:03}",
        "meta": {
            "description": "Public description",
            "categories": [{"name": "Development"}],
            "secret": "never-store",
        },
        "credentials": "never-store",
    }


class Provider:
    def __init__(self):
        self.calls = []
        self.fail = False

    def list_toolkits(self, search="", cursor=None):
        self.calls.append((search, cursor))
        if cursor is None:
            return {"items": [toolkit(i) for i in range(55)], "next_cursor": "second"}
        if self.fail:
            raise ComposioError("unsafe provider details")
        return {"items": [toolkit(i) for i in range(55, 75)], "next_cursor": None}


@pytest.fixture
def provider(database, monkeypatch):
    @contextmanager
    def lock():
        with database.kw["bind"].connect() as connection:
            yield connection

    provider = Provider()
    monkeypatch.setattr(catalog, "_catalog_lock", lock)
    monkeypatch.setattr(catalog, "get_composio_client", lambda: provider)
    return provider


def test_refresh_paginates_and_searches_locally(client, database, provider, monkeypatch):
    import app.tools_api as api

    monkeypatch.setattr(api, "get_composio_client", lambda: provider)
    cold = client.get("/api/composio/toolkits")
    assert cold.status_code == 503
    assert cold.headers["retry-after"] == "15"
    assert catalog.refresh_catalog() == "refreshed"
    assert provider.calls == [("", None), ("", "second")]
    assert catalog.refresh_catalog() == "fresh"
    with database() as session:
        snapshot = session.get(ToolkitCatalogCache, catalog.CATALOG_ID)
        assert len(snapshot.items) == 75
        assert "never-store" not in str(snapshot.items)
    first = client.get("/api/composio/toolkits").json()
    assert len(first["items"]) == catalog.PAGE_SIZE
    second = client.get("/api/composio/toolkits", params={"cursor": first["next_cursor"]}).json()
    assert len(second["items"]) == 25 and second["next_cursor"] is None
    assert first["items"][-1]["slug"] != second["items"][0]["slug"]
    result = client.get("/api/composio/toolkits", params={"search": "APP_074"}).json()
    assert [item["slug"] for item in result["items"]] == ["app_074"]
    categories = client.get("/api/composio/toolkits", params={"search": "development"}).json()
    assert len(categories["items"]) == catalog.PAGE_SIZE
    invalid = client.get(
        "/api/composio/toolkits", params={"search": "different", "cursor": first["next_cursor"]}
    )
    assert invalid.status_code == 400
    assert client.get("/api/composio/toolkits", params={"cursor": "bad!"}).status_code == 400
    assert len(provider.calls) == 2


def test_failed_refresh_preserves_snapshot_and_backs_off(database, provider, caplog):
    assert catalog.refresh_catalog() == "refreshed"
    old = datetime.now(UTC) - timedelta(days=2)
    with database.begin() as session:
        session.get(ToolkitCatalogCache, catalog.CATALOG_ID).refreshed_at = old
    provider.fail = True
    assert catalog.refresh_catalog() == "failed"
    assert catalog.refresh_catalog() == "backoff"
    with database() as session:
        snapshot = session.get(ToolkitCatalogCache, catalog.CATALOG_ID)
        assert len(snapshot.items) == 75
        assert catalog._utc(snapshot.refreshed_at) == old
        assert catalog._utc(snapshot.retry_after) > datetime.now(UTC)
    assert "unsafe provider details" not in caplog.text
    with database.begin() as session:
        session.get(ToolkitCatalogCache, catalog.CATALOG_ID).retry_after = datetime.now(
            UTC
        ) - timedelta(seconds=1)
    provider.fail = False
    assert catalog.refresh_catalog() == "refreshed"
    with database() as session:
        assert session.get(ToolkitCatalogCache, catalog.CATALOG_ID).retry_after is None


def test_no_partial_snapshot_on_cold_failure_and_retry(database, provider):
    provider.fail = True
    assert catalog.refresh_catalog() == "failed"
    with database() as session:
        snapshot = session.get(ToolkitCatalogCache, catalog.CATALOG_ID)
        assert snapshot.items == [] and snapshot.refreshed_at is None
    assert catalog.refresh_catalog() == "backoff"
    assert len(provider.calls) == 2


def test_lock_contention_and_cancel_do_not_fetch_or_publish(database, provider, monkeypatch):
    from threading import Event

    @contextmanager
    def unavailable():
        yield None

    monkeypatch.setattr(catalog, "_catalog_lock", unavailable)
    assert catalog.refresh_catalog() == "locked"
    assert not provider.calls

    @contextmanager
    def lock():
        with database.kw["bind"].connect() as connection:
            yield connection

    monkeypatch.setattr(catalog, "_catalog_lock", lock)
    stop = Event()
    stop.set()
    assert catalog.refresh_catalog(stop) == "stopped"
    assert not provider.calls
    with database() as session:
        assert session.get(ToolkitCatalogCache, catalog.CATALOG_ID) is None


@pytest.mark.parametrize("cursor", ["repeat", 123, "x" * 2049])
def test_invalid_or_repeated_provider_cursor_rejects_snapshot(cursor):
    client = MagicMock()
    client.list_toolkits.return_value = {"items": [toolkit(1)], "next_cursor": cursor}
    with pytest.raises(ComposioError):
        catalog.fetch_catalog(client)


def test_session_lock_released_after_error(monkeypatch):
    connection = MagicMock()
    connection.scalar.side_effect = [True, True]
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = connection
    monkeypatch.setattr(catalog, "engine", engine)
    with pytest.raises(RuntimeError), catalog._catalog_lock() as locked:
        assert locked is connection
        raise RuntimeError("interrupted")
    assert connection.scalar.call_count == 2
    assert connection.commit.call_count == 2


def test_lock_release_failure_invalidates_connection(monkeypatch):
    connection = MagicMock()
    connection.scalar.side_effect = [True, RuntimeError("connection lost")]
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = connection
    monkeypatch.setattr(catalog, "engine", engine)
    with catalog._catalog_lock():
        pass
    connection.invalidate.assert_called_once()
