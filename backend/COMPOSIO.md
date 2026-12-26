# Composio setup

AirFlow uses Composio for app discovery, managed authentication and tool
execution. Composio stores provider credentials and refreshes tokens when the
provider supports it. AirFlow stores the Composio connected-account ID and
tool metadata in its database. The server never sends its Composio API key to
the browser.

## Configure locally

1. Create a Composio project and obtain its API key from the Composio dashboard.
2. Set `COMPOSIO_API_KEY` in `backend/.env` or in the environment of both the
   API and worker. Keep the key private and never commit it.
3. From `backend`, run `uv run alembic upgrade head` against the intended
   database. Migrations do not run automatically.
4. Start the backend with `uv run python main.py` and the frontend with
   `npm run dev` from `frontend`. Restart both backend processes after
   changing the key.
5. Open the workspace marketplace, select a toolkit and follow the connection
   link. After consent, refresh the connection in AirFlow to check its status
   and load tools. Enable the desired tools on an agent before starting a run.

The marketplace requires a configured key. Local Format JSON and Text
statistics tools remain available without one. Connection failures can result
from an unavailable toolkit, project restrictions, denied consent or expired
authorization. Reconnect from the workspace when needed.

The default return address is `http://localhost:3000/workspace`. Set
`AIRFLOW_FRONTEND_URL` if the dashboard uses another origin. Treat hosted
connection links as sensitive and avoid sharing them.

## Toolkit catalog cache

The AirFlow worker fetches the complete native toolkit catalog on startup when
no fresh snapshot exists. It checks every minute and refreshes snapshots older
than 24 hours. API requests search and paginate the shared PostgreSQL snapshot
locally. If a refresh fails, the previous snapshot remains available and the
worker retries after five minutes. A new installation may briefly show a
catalog preparation message while the first fetch runs. Start the worker with
`uv run python main.py` or run `uv run python -m app.jobs` alongside a
separate API process. Connection authorization and tool execution still use
live Composio requests.

## Authentication and permissions

Composio supplies managed OAuth applications for supported toolkits. Availability,
consent screens, scopes and refresh behavior depend on the toolkit and provider.
Some toolkits require a custom authentication configuration or a different
authentication method. AirFlow's managed connection flow does not configure
custom OAuth applications or accept provider tokens from the browser. Toolkits
without a supported managed configuration cannot be connected through this flow.

Each workspace uses its own Composio user identifier. AirFlow checks workspace
ownership when accessing a connection and checks the connected account's
identity and toolkit before using it. The key grants access to the Composio
project, so restrict access to the server and project. AirFlow is currently a
local, single-user application without authentication or tenant isolation.
Keep the API and dashboard private and bound to loopback.

AirFlow only offers tools that Composio marks read-only and does not mark as
creating, updating or destructive. Metadata is supplied by the integration and
cannot guarantee the absence of side effects. Review tool descriptions and
provider permissions before granting access. Runs check the current workspace
connection and agent grants before execution. Disconnecting removes access in
AirFlow and requests removal of the Composio connected account.

## Existing connections

The migration preserves existing records and adds storage for Composio account
IDs. Legacy MCP and OAuth connections are not converted or silently connected
to Composio. Reconnect the corresponding app through the new marketplace and
update affected agents to use the new tools. Existing run history remains
available. Review old provider authorizations separately if they need revoking.

For Composio's managed authentication behavior, see the
[Composio connection documentation](https://docs.composio.dev/docs/sessions/connections).
