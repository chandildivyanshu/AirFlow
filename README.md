# Agent Execution Platform

A local, single-user platform for running a reusable agent through a durable
**Start → Agent → Approval → Save result → End** workflow. Approval resumes the
run after the API and worker restart. Rejection ends it without saving.

## Local development

Install Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js 24, and a
Neon PostgreSQL database. Run the setup commands from the repository root.

If `backend/.env` does not exist, copy `backend/.env.example` to it. Set `DATABASE_URL`
with the direct connection string from the Neon console. Use the non-pooler
host and keep `sslmode=require` or a stronger verification mode. Percent-encode
special characters in credentials. The format is
`postgresql://USER:PASSWORD@ep-example.region.aws.neon.tech/neondb?sslmode=require&channel_binding=require`.
A process-level `DATABASE_URL` overrides the file. Keep the connection string
private and confirm the target before running migrations.

Install dependencies and apply migrations once.

```sh
cd backend
uv sync --frozen
uv run alembic upgrade head
cd ../frontend
npm ci
```

Repeat `uv run alembic upgrade head` from `backend` after schema changes.
Migrations do not run automatically at startup. The worker initializes its own
DBOS and LangGraph tables. Its first startup can take several minutes on Neon.

Start the backend in the first terminal from the repository root. This starts
the API and DBOS worker together.

```sh
cd backend
uv run python main.py
```

On Windows, you can also use the virtual environment directly. If PowerShell
scripts are disabled, open Command Prompt in `backend` and run
`.venv\Scripts\activate.bat`, then `python main.py`.

Start the dashboard in the second terminal from the repository root.

```sh
cd frontend
npm run dev
```

Press Ctrl+C in each terminal to stop the processes.

### Separate API and worker

For development that needs separate processes, use these commands in place of
`uv run python main.py`. Run each from `backend` in its own terminal.

```sh
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```sh
uv run python -m app.jobs
```

## Dashboard and credentials

Open http://127.0.0.1:3000. The API documentation is at
http://127.0.0.1:8000/docs. The dashboard proxies requests to the API.

Choose a provider and model when creating or editing an agent. The default is
DeepSeek with `deepseek-flash`. Existing agents with an unrecognized provider
must be updated before starting a new run. Model IDs are sent only to the
selected provider's configured endpoint. The provider determines model
availability and pricing.

Configure a workspace key in the dashboard, or copy
`backend/.env.example` to `backend/.env` and set a server-side fallback key
such as `DEEPSEEK_API_KEY` or `OPENAI_API_KEY`. Workspace keys take precedence.
Restart the API and worker after changing environment keys. Keys are never
returned by the API. Workspace keys are encrypted in PostgreSQL using a local
key stored in `backend/.secrets/fernet.key`, which is ignored by Git. Keep
that file private and back it up securely with the database. Losing it makes
the workspace keys unreadable. Deleting or rotating a workspace key
invalidates queued runs pinned to that key. Environment-backed runs retain
their environment source even if a workspace key is later added.

Provider requests incur charges according to the selected provider's rates.
Review the selected model and credential source before starting a run.

Set `BACKEND_URL` in the frontend environment to change the API address.
Business tables are managed by Alembic. The worker initializes its own DBOS
and LangGraph tables in PostgreSQL.

## Restart verification

1. Create a workspace, an agent, and a workflow in the dashboard.
2. Start a run from the playground and wait for approval.
3. Stop the API and worker, leaving the Neon database available.
4. Restart both, open the run in history, and approve it. Verify one result
   appears in the workspace results. Repeat with rejection and verify no
   result is saved.

The service is intended for local use. It has no authentication or tenant
isolation. Keep it private and bound to loopback.

## Verification

```sh
cd backend
uv run ruff check .
uv run ruff format --check .
uv run pytest
cd ../frontend
npm run lint
npm run typecheck
npm run build
```

The PostgreSQL restart smoke test uses a separate disposable loopback database
when `RUN_POSTGRES_SMOKE=1` and `TEST_DATABASE_URL` are explicitly set. Never
point that test at your Neon database. CI provisions a disposable PostgreSQL
service for this test.

See [ROADMAP.md](ROADMAP.md) for the current milestone and future scope.
