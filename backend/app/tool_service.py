"""Workspace-scoped tool catalog and bounded direct Composio execution."""

import json
import re
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.composio import (
    TOOL,
    TOOLKIT,
    ComposioError,
    ComposioNotFound,
    get_composio_client,
    workspace_user_id,
)
from app.models import ToolConnection

MAX_ARGUMENT_BYTES = 16_384
MAX_RESULT_BYTES = 65_536
VERSION = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


class ToolError(Exception):
    """A safe message suitable for API responses and execution events."""


class AccountMissing(ToolError):
    """The referenced account no longer exists in the configured Composio project."""


BUILTINS = [
    {
        "id": "format_json",
        "name": "format_json",
        "description": "Format a JSON value with indentation.",
        "input_schema": {
            "type": "object",
            "properties": {"value": {}},
            "required": ["value"],
            "additionalProperties": False,
        },
        "source": "builtin",
        "connection_id": None,
        "connection_name": None,
        "read_only": True,
    },
    {
        "id": "text_statistics",
        "name": "text_statistics",
        "description": "Count characters, words, and lines in text.",
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string", "maxLength": 12_000}},
            "required": ["text"],
            "additionalProperties": False,
        },
        "source": "builtin",
        "connection_id": None,
        "connection_name": None,
        "read_only": True,
    },
]


def json_size(value: Any) -> int:
    try:
        return len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode())
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ToolError("Invalid JSON value") from None


def safe_schema(schema: Any) -> bool:
    def walk(value: Any, depth: int) -> bool:
        if depth > 16:
            return False
        if isinstance(value, dict):
            if any(key in value for key in ("$ref", "$dynamicRef", "$recursiveRef")):
                return False
            return all(walk(item, depth + 1) for item in value.values())
        if isinstance(value, list):
            return all(walk(item, depth + 1) for item in value)
        return True

    try:
        if not isinstance(schema, dict) or schema.get("type") != "object":
            return False
        if json_size(schema) > 16_384 or not walk(schema, 0):
            return False
        Draft202012Validator.check_schema(schema)
        return True
    except (ToolError, SchemaError, RecursionError):
        return False


def validate_arguments(schema: dict[str, Any], arguments: Any) -> None:
    if not isinstance(arguments, dict) or json_size(arguments) > MAX_ARGUMENT_BYTES:
        raise ToolError("Tool arguments must be a bounded JSON object")
    if not safe_schema(schema):
        raise ToolError("Tool schema is unavailable")
    try:
        if not Draft202012Validator(schema).is_valid(arguments):
            raise ToolError("Arguments do not match the tool schema")
    except (RecursionError, ValueError, TypeError):
        raise ToolError("Arguments do not match the tool schema") from None


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): (
                "[redacted]"
                if re.search(
                    r"(?i)(authorization|api.?key|password|secret|token|credential)", str(key)
                )
                else sanitize(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        return re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [redacted]", value)
    return value


def normalize_schema(parameters: Any) -> dict | None:
    if not isinstance(parameters, dict):
        return None
    if parameters.get("type") == "object":
        schema = parameters
    else:
        # Composio also documents a property map with per-property required flags.
        properties, required = {}, []
        for name, spec in parameters.items():
            if not isinstance(name, str) or not isinstance(spec, dict):
                return None
            properties[name] = dict(spec)
            required_flag = properties[name].get("required")
            if isinstance(required_flag, bool):
                properties[name].pop("required")
            if required_flag is True:
                required.append(name)
        schema = {"type": "object", "properties": properties, "additionalProperties": False}
        if required:
            schema["required"] = required
    return schema if safe_schema(schema) else None


def normalize_tool(raw: Any, connection: ToolConnection) -> dict | None:
    if not isinstance(raw, dict):
        return None
    slug, version = raw.get("slug"), raw.get("version")
    toolkit = raw.get("toolkit") or {}
    tags = raw.get("tags") or []
    if (
        not isinstance(slug, str)
        or not TOOL.fullmatch(slug)
        or not isinstance(version, str)
        or not VERSION.fullmatch(version)
        or not isinstance(toolkit, dict)
        or toolkit.get("slug") != connection.server_key
        or not isinstance(tags, list)
        or raw.get("is_deprecated") is True
    ):
        return None
    schema = normalize_schema(raw.get("input_parameters"))
    if schema is None:
        return None
    read_only = "readOnlyHint" in tags and not any(
        tag in tags for tag in ("createHint", "updateHint", "destructiveHint")
    )
    description = raw.get("human_description") or raw.get("description") or slug
    if not isinstance(description, str):
        description = slug
    return {
        "id": f"composio:{connection.id}:{slug}",
        "name": slug,
        "description": description[:1000],
        "input_schema": schema,
        "source": "composio",
        "connection_id": connection.id,
        "connection_name": connection.name,
        "read_only": read_only,
        "version": version,
    }


def owned_account(connection: ToolConnection) -> dict:
    if not connection.composio_account_id or not TOOLKIT.fullmatch(connection.server_key):
        raise ToolError("Reconnect this Composio account first")
    try:
        account = get_composio_client().get_account(connection.composio_account_id)
    except ComposioNotFound:
        raise AccountMissing("The Composio account no longer exists. Reconnect it.") from None
    except ComposioError as exc:
        raise ToolError(str(exc)) from None
    toolkit = account.get("toolkit") or {}
    if (
        account.get("id") != connection.composio_account_id
        or account.get("user_id") != workspace_user_id(connection.workspace_id)
        or not isinstance(toolkit, dict)
        or toolkit.get("slug") != connection.server_key
        or (account.get("experimental") or {}).get("account_type", "PRIVATE") != "PRIVATE"
    ):
        raise ToolError("Composio account does not belong to this workspace")
    return account


def discovered_tools(connection: ToolConnection) -> list[dict]:
    try:
        raw = get_composio_client().list_tools(connection.server_key)
    except ComposioError as exc:
        raise ToolError(str(exc)) from None
    tools = [tool for item in raw if (tool := normalize_tool(item, connection)) is not None]
    return list({tool["id"]: tool for tool in tools}.values())


def get_tool_catalog(session: Session, workspace_id: str) -> list[dict]:
    tools = list(BUILTINS)
    connections = session.scalars(
        select(ToolConnection).where(
            ToolConnection.workspace_id == workspace_id,
            ToolConnection.auth_type == "composio",
            ToolConnection.composio_status == "connected",
            ToolConnection.composio_account_id.is_not(None),
        )
    )
    for connection in connections:
        tools.extend(
            tool
            for tool in (connection.tools or [])
            if tool.get("read_only") is True
            and isinstance(tool.get("name"), str)
            and TOOL.fullmatch(tool["name"])
            and tool.get("id") == f"composio:{connection.id}:{tool['name']}"
            and safe_schema(tool.get("input_schema"))
        )
    return tools


def invoke_tool(
    session: Session, workspace_id: str, tool_id: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    tool = next(
        (item for item in get_tool_catalog(session, workspace_id) if item["id"] == tool_id), None
    )
    if tool is None:
        raise ToolError("Tool is unavailable in this workspace")
    validate_arguments(tool["input_schema"], arguments)
    if tool_id == "format_json":
        return {"formatted": json.dumps(arguments["value"], indent=2, ensure_ascii=False)}
    if tool_id == "text_statistics":
        value = arguments["text"]
        return {
            "characters": len(value),
            "words": len(value.split()),
            "lines": len(value.splitlines()),
        }
    connection = session.scalar(
        select(ToolConnection)
        .where(
            ToolConnection.id == tool["connection_id"], ToolConnection.workspace_id == workspace_id
        )
        .execution_options(populate_existing=True)
    )
    if connection is None:
        raise ToolError("Connection is no longer available")
    account = owned_account(connection)
    if account.get("status") != "ACTIVE" or account.get("is_disabled"):
        raise ToolError("Reconnect this Composio account first")
    try:
        client = get_composio_client()
        latest = normalize_tool(client.get_tool(tool["name"]), connection)
        if (
            latest is None
            or not latest["read_only"]
            or latest["input_schema"] != tool["input_schema"]
            or latest["version"] != tool.get("version")
        ):
            raise ToolError("Composio tool changed. Refresh the connection")
        result = client.execute(
            tool["name"],
            connection.composio_account_id,
            workspace_user_id(workspace_id),
            arguments,
            tool["version"],
        )
    except ComposioError as exc:
        raise ToolError(str(exc)) from None
    output = sanitize(result)
    if json_size(output) > MAX_RESULT_BYTES:
        raise ToolError("Composio tool result exceeded its limit")
    return output if isinstance(output, dict) else {"result": output}
