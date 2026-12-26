"""Shared, periodically refreshed public Composio toolkit metadata."""

import base64
import binascii
import hashlib
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.composio import TOOLKIT, ComposioClient, ComposioError, get_composio_client
from app.db import engine
from app.models import ToolkitCatalogCache

logger = logging.getLogger(__name__)
CATALOG_ID = "composio_native"
CATALOG_LOCK_ID = 729104612
FRESH_FOR = timedelta(hours=24)
RETRY_AFTER = timedelta(minutes=5)
CHECK_INTERVAL_SECONDS = 60
PAGE_SIZE = 50
MAX_PAGES = 200
MAX_ITEMS = 10_000


def _utc(value: datetime) -> datetime:
    # SQLite test databases may return naive timestamps.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@contextmanager
def _catalog_lock() -> Iterator[Connection | None]:
    """Hold a session lock across network I/O without an open transaction."""
    with engine.connect() as connection:
        acquired = False
        try:
            acquired = bool(
                connection.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": CATALOG_LOCK_ID})
            )
            connection.commit()
        except BaseException:
            # The server may have acquired the lock before the connection failed.
            connection.invalidate()
            raise
        try:
            yield connection if acquired else None
        finally:
            if acquired:
                try:
                    released = connection.scalar(
                        text("SELECT pg_advisory_unlock(:id)"), {"id": CATALOG_LOCK_ID}
                    )
                    connection.commit()
                    if not released:
                        connection.invalidate()
                except Exception as exc:
                    # A locked connection must never be returned to the pool.
                    logger.warning("Catalog lock release failed (%s)", type(exc).__name__)
                    connection.invalidate()


def normalize_toolkit(raw: Any) -> dict | None:
    """Copy only public display fields from a toolkit response."""
    if not isinstance(raw, dict):
        return None
    slug = raw.get("slug")
    meta = raw.get("meta") or {}
    if not isinstance(slug, str) or not TOOLKIT.fullmatch(slug) or not isinstance(meta, dict):
        return None
    name = raw.get("name")
    description = meta.get("description")
    logo = meta.get("logo")
    categories = meta.get("categories") or []
    return {
        "slug": slug,
        "name": name[:200] if isinstance(name, str) and name else slug,
        "description": description[:4000] if isinstance(description, str) else "",
        "logo": logo[:2048] if isinstance(logo, str) else None,
        "categories": [
            category["name"][:200]
            for category in categories[:50]
            if isinstance(category, dict) and isinstance(category.get("name"), str)
        ]
        if isinstance(categories, list)
        else [],
    }


def fetch_catalog(client: ComposioClient, stop: Event | None = None) -> list[dict] | None:
    """Fetch the entire native catalog. A stopped or incomplete fetch is never published."""
    items: dict[str, dict] = {}
    cursor = None
    seen: set[str] = set()
    for _ in range(MAX_PAGES):
        if stop is not None and stop.is_set():
            return None
        page = client.list_toolkits(cursor=cursor)
        batch = page.get("items")
        if not isinstance(batch, list):
            raise ComposioError("Composio returned an invalid toolkit catalog.")
        for raw in batch:
            if (item := normalize_toolkit(raw)) is not None:
                items[item["slug"]] = item
        if len(items) > MAX_ITEMS:
            break
        cursor = page.get("next_cursor")
        if not cursor:
            if not items:
                raise ComposioError("Composio returned an empty toolkit catalog.")
            return sorted(items.values(), key=lambda item: (item["name"].casefold(), item["slug"]))
        if not isinstance(cursor, str) or len(cursor) > 2048 or cursor in seen:
            raise ComposioError("Composio returned an invalid toolkit cursor.")
        seen.add(cursor)
    raise ComposioError("The Composio toolkit catalog exceeds the discovery limit.")


def refresh_catalog(stop: Event | None = None) -> str:
    """Refresh if due. A failed fetch retains the last complete snapshot."""
    try:
        client = get_composio_client()
    except ComposioError:
        return "unconfigured"
    with _catalog_lock() as connection:
        if connection is None:
            return "locked"
        now = datetime.now(UTC)
        with Session(bind=connection) as session:
            snapshot = session.get(ToolkitCatalogCache, CATALOG_ID)
            if snapshot is not None:
                if snapshot.retry_after and _utc(snapshot.retry_after) > now:
                    return "backoff"
                if snapshot.refreshed_at and _utc(snapshot.refreshed_at) + FRESH_FOR > now:
                    return "fresh"
        # No database transaction remains open while contacting Composio.
        try:
            items = fetch_catalog(client, stop)
        except ComposioError as exc:
            with Session(bind=connection) as session, session.begin():
                snapshot = session.get(ToolkitCatalogCache, CATALOG_ID)
                if snapshot is None:
                    snapshot = ToolkitCatalogCache(id=CATALOG_ID, items=[])
                    session.add(snapshot)
                snapshot.retry_after = datetime.now(UTC) + RETRY_AFTER
            # Provider response bodies and credentials must never be logged.
            logger.warning("Composio catalog refresh failed (%s)", type(exc).__name__)
            return "failed"
        if items is None or (stop is not None and stop.is_set()):
            return "stopped"
        # One row and one commit make the complete replacement visible atomically.
        with Session(bind=connection) as session, session.begin():
            snapshot = session.get(ToolkitCatalogCache, CATALOG_ID)
            if snapshot is None:
                snapshot = ToolkitCatalogCache(id=CATALOG_ID)
                session.add(snapshot)
            snapshot.items = items
            snapshot.refreshed_at = datetime.now(UTC)
            snapshot.retry_after = None
        return "refreshed"


def _search_key(search: str) -> str:
    return hashlib.sha256(search.encode()).hexdigest()[:16]


def _encode_cursor(offset: int, search: str) -> str:
    return base64.urlsafe_b64encode(f"{offset}:{_search_key(search)}".encode()).decode().rstrip("=")


def _decode_cursor(cursor: str, search: str) -> int:
    try:
        decoded = base64.b64decode(
            cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True
        ).decode()
        offset, key = decoded.split(":")
        if not offset.isascii() or not offset.isdecimal() or key != _search_key(search):
            raise ValueError
        value = int(offset)
        if value <= 0 or value > MAX_ITEMS or value % PAGE_SIZE:
            raise ValueError
        return value
    except (ValueError, UnicodeError, binascii.Error):
        raise ValueError("Invalid toolkit cursor.") from None


def catalog_page(items: list[dict], search: str, cursor: str | None) -> dict:
    query = search.strip().casefold()
    offset = _decode_cursor(cursor, query) if cursor else 0
    matching = [
        item
        for item in items
        if not query
        or any(
            query in value.casefold()
            for value in (item["slug"], item["name"], item["description"], *item["categories"])
        )
    ]
    end = offset + PAGE_SIZE
    return {
        "items": matching[offset:end],
        "next_cursor": _encode_cursor(end, query) if end < len(matching) else None,
    }
