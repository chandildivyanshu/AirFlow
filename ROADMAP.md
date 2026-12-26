# AirFlow

Build reusable agents, grant them access to selected tools, connect them in visual workflows, and run those workflows manually or automatically.

**Current target — V2.15.** Finish the sequential workflow builder, then add durable agent chat and user isolation. Keep the application private until authentication and isolation are verified. See [V2 architecture and requirements](docs/architecture-v2.md).

## V1 — Run one workflow and resume after restart

A user runs **Start → Agent → Approval → Save result → End** from a dashboard. The built-in tool saves an approved result to the workspace. Rejection ends the run without saving.

### V1.1 — First coding session

- [x] Create a FastAPI app using uv, a health endpoint, and a Pytest smoke test.
- [x] Use Neon PostgreSQL for application data and Alembic for versioned schema changes.
- [x] Create and retrieve one workspace and one agent through the API. Store the agent name, instructions and model.
- [x] Verify the records survive a restart and document local startup commands.

Every agent run uses a real provider and can incur charges. Only automated tests
simulate provider responses. Preserve existing DeepSeek connections and require
an explicit model selection before running agents that used the retired offline option.

### V1.2 — Execute an agent

- [x] Choose a provider and model per agent. Manage encrypted workspace keys and local server credentials.
- [x] Run one agent through LiteLLM and return its output. Set timeouts, token limits and an iteration cap.
- [x] Store runs, node status, timestamps, usage and sanitized errors.

### V1.3 — Make approval durable

- [x] Define a small Pydantic workflow schema and compile the supported nodes into LangGraph. Begin with a fixed sequence.
- [x] Pin each run to an immutable workflow and agent configuration. Map each run to its own LangGraph thread.
- [x] Use the PostgreSQL checkpointer and a LangGraph interrupt for approval. Keep the save action in a separate node.
- [x] Record approval decisions atomically and make saving idempotent with a unique operation ID.
- [x] Test restart, approval, rejection and duplicate submissions.

### V1.4 — Add background execution and a minimal dashboard

- [x] Use a DBOS worker to advance a run until it finishes or waits. Enqueue a resume job after approval.
- [x] Persist ordered events and stream them through SSE. Replay missed events on reconnect.
- [x] Build a Next.js dashboard with workspace and agent forms, a workflow template, a manual playground, run history and pending approvals.
- [x] Show node status, tool calls, output, latency and token counts. Add basic CI with Ruff, ESLint and Pytest.

**V1 demo** — Start a run, stop the API and worker at approval, restart both, reopen the dashboard and approve. Verify exactly one saved result. Repeat with rejection and verify no result. Keep V1 local and single-user.

### First deployment

After the V1 demo passes, deploy minimal V1 to the platform the user selects. Keep the single-user instance private until access controls are in place. Verify restart and resume in the hosted environment.

## V2 — Redesign the product and build reusable workflows visually

### V2.1 — Establish AirFlow identity

- [x] Use the AirFlow name and wing symbol for the wordmark and favicon.
- [x] Review the landing page and workspace design directions with the user before rollout.

### V2.2 — Apply the approved interface

- [x] Build a landing page with a scroll driven introduction and an interactive five-step workflow walkthrough. Link to the workspace and workspace creation.
- [x] Use lightweight SVG and CSS motion, preserve native scrolling and keep the diagram available with reduced motion.
- [x] Prototype the workspace home, workflow editor and live run inspector together and review them with the user.
- [x] Redesign onboarding, workspace navigation, agents, providers, workflows, playground, history and approvals, including empty, loading and error states.
- [ ] Finish responsive, keyboard, contrast and reduced motion checks across the journey to the first approved result and recovery from a failed run.

### V2.3 — Define tools and connections architecture

- [x] Add workspace connections, discovered tool schemas, agent grants and invocation records. Encrypt connection credentials and keep them outside prompts and workflow definitions.
- [x] Define the permission checks and tool interface for basic read-only actions. External write actions and their approval policies remain future work.

### V2.4 — Discover MCP tools

- [x] Connect the public Microsoft Learn MCP service over HTTP and verify live tool discovery.
- [x] Store discovered tools under their connection and workspace, with refresh and failure handling.
- [ ] Verify a live authenticated custom MCP connection. Credential handling has automated coverage.

### V2.5 — Test tools and manage permissions

- [x] Add a connection and tool playground for read-only calls with inputs, outputs, errors and invocation history.
- [x] Verify a live read-only Microsoft Learn query.
- [x] Let users grant selected tools to agents and enforce workspace ownership and grants on invocation.

### V2.6 — Enable agent tool calling

- [x] Allow agents to call granted read-only tools with validated inputs, bounded iterations and recorded tool operations.
- [x] Recheck live grants and tool schemas before execution and when resuming recorded tool operations.
- [x] Cover the DeepSeek model tool calling exchange with simulated responses in automated tests. A paid live model call was not performed.

### V2.7–V2.10 — Workflow and deployment groundwork

- [x] Add React Flow, draft layout storage and a version 2 graph schema with sequential path validation.
- [x] Add workflow version storage and migration groundwork.
- [ ] Connect the visual editor to draft saving, validation and publication. The current UI and runtime still use the fixed template.
- [ ] Complete multi-agent execution, per-node outputs and immutable run snapshots.
- [ ] Add authentication and workspace ownership before shared deployment. Revised delivery is tracked in V2.17.

### V2.11 — AirFlow MCP Marketplace

- [x] Add a searchable marketplace backed by the official MCP Registry and a separate operator-reviewed catalog. Keep registry listings browse-only until reviewed.
- [x] Add workspace OAuth connections with PKCE, encrypted credentials, token refresh and reconnect handling. Keep tokens out of browser responses and agent context.
- [x] Connect marketplace entries to tool discovery, agent grants and connection management.
- [ ] Verify a live OAuth integration using a registered client and a trusted server configuration. Test token rotation and restart against the selected provider before shared deployment.

**Marketplace demo** — Sync the registry, connect a reviewed server, grant a discovered tool to an agent and run it. Verify expired or revoked authorization requests reconnection and unreviewed listings cannot connect.

### V2.12 — Curated discovery and automatic OAuth

- [x] Replace bulk registry synchronization with 25 curated catalog entries and on-demand official registry search. Search results are not stored.
- [x] Discover OAuth metadata and use client metadata or dynamic registration where supported. Encrypt client credentials and tokens and retain refresh and reconnect handling.
- [x] Require explicit review of unfamiliar tools before agent access and invalidate review when tool metadata changes.
- [ ] Verify a live provider login and tool review locally. Providers without compatible automatic registration still require operator configuration.

**Catalog note** — Curated entries are editorial selections. The directory-based update below adds vendor and directory provenance.

### V2.13 — Vendor-official directory catalog

- [x] Refresh the curated catalog using the MCP Servers official directory and vendor documentation.
- [x] Connect supported hosted endpoints through the existing OAuth flow. Keep local-only or unsupported entries browse-only.
- [x] Label on-demand registry results as publisher-unverified and preserve existing connections.
- [ ] Verify a live provider login locally after applying migrations.

### V2.14 — Managed integrations with Composio

- [x] Choose Composio-managed connections and tool actions for the personal project. The custom MCP marketplace and OAuth implementation are superseded.
- [x] Replace the custom connector UI and backend with Composio toolkits, account linking and scoped tool execution.
- [x] Cache the native toolkit catalog in PostgreSQL for 24 hours. Refresh in the worker and retain the previous catalog if refresh fails.
- [ ] Verify a real connection using a Composio project key. Keep AirFlow's agent grants, limits and execution history.

Retain historical Alembic revisions so existing databases can upgrade. Legacy connection records are not automatically converted to Composio accounts.

## Remaining V2 delivery

The completed and superseded marketplace work above is retained for history.
Composio is the active integration path. Current design decisions and research
are in [V2 architecture and requirements](docs/architecture-v2.md).

### V2.15 — Sequential visual workflows

- [ ] Build an editable React Flow canvas with Start, Agent, Approval, Save result and End nodes.
- [ ] Save drafts and layout separately. Validate the single path, agent ownership, input mappings and approval before saving a result.
- [ ] Publish immutable versions and run a selected published version with an input.
- [ ] Compile the validated graph in LangGraph. Snapshot each agent and track outputs and usage per node.
- [ ] Show node status, tool activity and output in the run inspector. Verify approval, rejection and restart recovery with two agents.

### V2.16 — Durable agent chat

- [ ] Add a chat screen with agent selection, conversation list and message history.
- [ ] Store conversations and ordered messages in Neon. Link each turn to a durable run and prevent duplicate submissions.
- [ ] Reuse agent grants, tool limits, checkpoints and run events. Start with status and final-response streaming.
- [ ] Bound the history sent to the model. Test reload, failed turns and worker restart.

### V2.17 — Sign-in and isolation

- [ ] Add Clerk sign-in to Next.js and verify sessions in FastAPI.
- [ ] Associate personal workspaces with verified users. Enforce ownership across resources, streams and credentials.
- [ ] Restrict chat history to its owner and define a safe migration path for existing local data.
- [ ] Test cross-user access denial and authenticated run streaming before enabling shared deployment.

### V2.18 — Portfolio demo and release checks

- [ ] Demonstrate agent setup, a Composio read-only tool, a two-agent workflow and chat.
- [ ] Verify approval recovery, permission changes, bounded usage, keyboard access and error states.
- [ ] Document setup and deployment configuration. Choose a host with the user before deploying.

## Later backlog

- Add conditional paths or parallel joins only after sequential workflows are reliable.
- Add approved external write actions with idempotency and reconciliation before retries.
- Consider one authenticated API, signed webhook or scheduled trigger as a separate milestone.
- Add document retrieval with pgvector only when a concrete use case needs semantic search.
- Consider cross-conversation memory, team workspaces, custom MCP connections and delegation after the core demo.

## Architecture decisions

| Area | Choice |
| --- | --- |
| Application | Modular monolith with one API and worker startup command |
| Frontend | Next.js, TypeScript, Tailwind CSS and npm |
| Editor | React Flow for canvas interactions, backend validation for execution |
| Backend | FastAPI, Pydantic, SQLAlchemy, Alembic and uv |
| Persistence | Neon PostgreSQL for application data, chat history, checkpoints and jobs |
| Agents and tools | LiteLLM for models, Composio for managed toolkits and connections |
| Runtime | LangGraph for routing, interrupts and checkpoints, DBOS for background jobs |
| Identity | Clerk sessions with application-owned workspace authorization |
| Monitoring | Persisted run events over SSE, optional tracing later |
| Retrieval | pgvector deferred until semantic retrieval is needed |

Keep business records separate from framework-managed checkpoint and job tables.
Chat transcripts are application records. Checkpoints support execution recovery.
No arbitrary uploaded code, executable condition expressions or user-provided shell
commands. Keep the application private until authentication and isolation pass.
