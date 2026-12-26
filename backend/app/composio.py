"""Server-side access to Composio's direct tools and hosted connection links."""

import json
import re
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from app.config import get_settings

BASE_URL = "https://backend.composio.dev/api/v3.1"
TOOLKIT = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
TOOL = re.compile(r"^[A-Z][A-Z0-9_]{0,159}$")
RESOURCE_ID = re.compile(r"^[A-Za-z0-9_-]{1,160}$")
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class ComposioError(Exception):
    """An error safe to display without exposing provider responses or credentials."""


class ComposioNotFound(ComposioError):
    """A requested Composio resource no longer exists in this project."""


def workspace_user_id(workspace_id: str) -> str:
    return f"airflow-workspace-{workspace_id}"


def get_composio_client() -> "ComposioClient":
    key = get_settings().composio_api_key
    if key is None or not key.get_secret_value().strip():
        raise ComposioError("Set COMPOSIO_API_KEY in the backend environment and restart AirFlow.")
    return ComposioClient(key.get_secret_value().strip())


def valid_connect_url(value: Any) -> bool:
    if not isinstance(value, str) or len(value) > 4096:
        return False
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        return (
            url.scheme == "https"
            and (host == "composio.dev" or host.endswith(".composio.dev"))
            and url.username is None
            and url.password is None
            and url.port in (None, 443)
        )
    except ValueError:
        return False


class ComposioClient:
    def __init__(self, api_key: str):
        self._api_key = api_key

    def _redact_api_key(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                str(key).replace(self._api_key, "[redacted]"): self._redact_api_key(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [self._redact_api_key(item) for item in value]
        if isinstance(value, str):
            return value.replace(self._api_key, "[redacted]")
        return value

    def _request(
        self, method: str, path: str, *, params: dict | None = None, body: dict | None = None
    ) -> dict:
        try:
            with httpx.Client(
                timeout=25,
                follow_redirects=False,
                trust_env=False,
                headers={"x-api-key": self._api_key, "Accept-Encoding": "identity"},
            ) as client:
                with client.stream(method, BASE_URL + path, params=params, json=body) as response:
                    if response.status_code in (401, 403):
                        raise ComposioError("Composio rejected the API key or project permissions.")
                    if response.status_code == 404:
                        raise ComposioNotFound("The Composio resource was not found.")
                    if response.status_code >= 300:
                        raise ComposioError(
                            "Composio could not complete the request. Check the connection."
                        )
                    content = bytearray()
                    for chunk in response.iter_bytes():
                        content.extend(chunk)
                        if len(content) > MAX_RESPONSE_BYTES:
                            raise ComposioError(
                                "Composio returned a response that exceeds the limit."
                            )
                    result = json.loads(content) if content else {}
                    if not isinstance(result, dict):
                        raise ValueError
                    return result
        except (httpx.HTTPError, ValueError, TypeError, RecursionError):
            raise ComposioError(
                "Composio is unavailable or returned an invalid response."
            ) from None

    def list_toolkits(self, search: str = "", cursor: str | None = None) -> dict:
        params: dict[str, Any] = {"limit": 50, "type": "native"}
        if search:
            params["search"] = search
        if cursor:
            params["cursor"] = cursor
        # Only public metadata is used for discovery. Never persist an echoed key.
        return self._redact_api_key(self._request("GET", "/toolkits", params=params))

    def start_link(self, toolkit: str, user_id: str) -> tuple[str, str]:
        if not TOOLKIT.fullmatch(toolkit):
            raise ComposioError("Invalid Composio toolkit.")
        configs = self._request(
            "GET",
            "/auth_configs",
            params={"toolkit_slug": toolkit, "is_composio_managed": "true", "limit": 200},
        ).get("items", [])
        config_id = next(
            (
                item.get("id")
                for item in configs
                if isinstance(item, dict)
                and (item.get("toolkit") or {}).get("slug") == toolkit
                and item.get("is_composio_managed") is True
                and item.get("status") == "ENABLED"
                and not item.get("is_disabled", False)
            ),
            None,
        )
        if not config_id:
            config = self._request(
                "POST",
                "/auth_configs",
                body={
                    "toolkit": {"slug": toolkit},
                    "auth_config": {
                        "type": "use_composio_managed_auth",
                    },
                },
            )
            config_id = config.get("id") or (config.get("auth_config") or {}).get("id")
        if not isinstance(config_id, str) or not RESOURCE_ID.fullmatch(config_id):
            raise ComposioError(
                "A managed Composio auth configuration is unavailable for this toolkit."
            )
        prefix = "airflow-workspace-"
        if not user_id.startswith(prefix):
            raise ComposioError("Invalid AirFlow workspace identity.")
        callback = (
            get_settings().frontend_url.rstrip("/")
            + "/workspace?"
            + urlencode(
                {
                    "view": "connections",
                    "workspace": user_id.removeprefix(prefix),
                }
            )
        )
        link = self._request(
            "POST",
            "/connected_accounts/link",
            body={
                "auth_config_id": config_id,
                "user_id": user_id,
                "callback_url": callback,
            },
        )
        account_id, url = link.get("connected_account_id"), link.get("redirect_url")
        if not isinstance(account_id, str) or not RESOURCE_ID.fullmatch(account_id):
            raise ComposioError("Composio did not return a valid connection.")
        if not valid_connect_url(url):
            raise ComposioError("Composio did not return a valid hosted connection link.")
        return account_id, url

    def get_account(self, account_id: str) -> dict:
        if not RESOURCE_ID.fullmatch(account_id):
            raise ComposioError("Invalid Composio connection.")
        return self._request("GET", f"/connected_accounts/{account_id}")

    def list_tools(self, toolkit: str) -> list[dict]:
        if not TOOLKIT.fullmatch(toolkit):
            raise ComposioError("Invalid Composio toolkit.")
        items, cursor = [], None
        for _ in range(50):
            params: dict[str, Any] = {
                "toolkit_slug": toolkit,
                "toolkit_versions": "latest",
                "limit": 100,
                "include_deprecated": "false",
            }
            if cursor:
                params["cursor"] = cursor
            page = self._request("GET", "/tools", params=params)
            batch = page.get("items")
            if not isinstance(batch, list):
                raise ComposioError("Composio returned an invalid tool catalog.")
            items.extend(batch)
            cursor = page.get("next_cursor")
            if not cursor:
                return items
        raise ComposioError("The Composio tool catalog exceeds the discovery limit.")

    def get_tool(self, slug: str, version: str | None = None) -> dict:
        if not TOOL.fullmatch(slug):
            raise ComposioError("Invalid Composio tool.")
        return self._request(
            "GET",
            f"/tools/{slug}",
            params={"version": version}
            if version
            else {
                "toolkit_versions": "latest",
            },
        )

    def execute(
        self, slug: str, account_id: str, user_id: str, arguments: dict, version: str
    ) -> dict:
        if not TOOL.fullmatch(slug) or not RESOURCE_ID.fullmatch(account_id) or not version:
            raise ComposioError("Invalid Composio execution request.")
        result = self._request(
            "POST",
            f"/tools/execute/{slug}",
            body={
                "connected_account_id": account_id,
                "user_id": user_id,
                "arguments": arguments,
                "version": version,
            },
        )
        if result.get("successful") is not True:
            raise ComposioError("Composio could not execute this tool. Check the connection.")
        return self._redact_api_key(result.get("data", {}))

    def delete_account(self, account_id: str) -> None:
        if not RESOURCE_ID.fullmatch(account_id):
            raise ComposioError("Invalid Composio connection.")
        self._request("DELETE", f"/connected_accounts/{account_id}")
