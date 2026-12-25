# Managed AI Agent Execution Platform

Build reusable agents, grant them access to selected tools, connect them in visual workflows, and run those workflows manually or automatically.

**Current target — V1.** Start with one agent and one workflow. Each version ends with a working demo. Later versions are a backlog, and their scope can change.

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

### Frontend redesign

- [ ] Review complete product flows on [Screenrove](https://screenrove.com/) and study [Linear's interface redesign](https://linear.app/now/how-we-redesigned-the-linear-ui). Compare two original visual directions using the same realistic workflow and run data before choosing one.
- [ ] Prototype the workspace home, workflow editor and live run inspector together. Review the prototypes with the user before rolling out the design.
- [ ] Define typography, spacing, color, icons, focus states and motion. Build shared navigation, forms, tables and panels. Avoid decorative metrics, repetitive cards and unnecessary effects.
- [ ] Redesign onboarding, workspace and project navigation, agents, providers, workflows, playground, history, approvals and settings. Include empty, loading, error and permission states.
- [ ] Let users switch from editing a workflow to watching a run on the same canvas. Inspect a step's inputs, output, latency and token usage without losing the current zoom or selection.
- [ ] Verify responsive layouts, keyboard navigation, contrast and reduced motion. Test the journey from an empty workspace to the first approved result and recovery from a failed run.

### Workflow and workspace capabilities

- [ ] Add Clerk authentication, workspace membership and tenant isolation before shared deployment. Test cross-workspace access denial across APIs, workers and event streams.
- [ ] Organize projects under workspaces. Reuse agents and connections across projects within a workspace.
- [ ] Add connection testing and role-based credential management before shared deployment. Keep secrets out of workflow JSON, prompts, checkpoints and logs.
- [ ] Use React Flow to create, edit and save sequential workflows with Start, Agent, Tool, Approval and End nodes.
- [ ] Separate canvas layout from execution configuration. Validate edges, reachability, input types and allowed node types. Reject cycles initially.
- [ ] Support structured outputs, field mapping, drafts and published versions. Recheck live permissions on resume.

**V2 demo** — Build two workflows using the same agent. Edit the agent while a run is paused and verify the existing run retains its original configuration.

## V3 — Connect MCP tools and coordinate multiple agents

- [ ] Connect one approved remote MCP service over HTTP. Test authentication, discover tools and select allowed tools per agent.
- [ ] Enforce workspace ownership, tool permissions and approval policies on every invocation. Start with read-only access.
- [ ] Add parallel branches, explicit joins and conditions using validated operators. Define what happens when a branch fails.
- [ ] Add run-wide token, cost, time, concurrency and tool-call limits. Bound context with explicit input mapping and LangChain middleware.
- [ ] Add cooperative pause, resume and cancellation. Retry transient failures with limits. Record tool operations and reconcile uncertain external writes before retrying.

**V3 demo** — Two agents independently examine input, a third consolidates their findings, and a human approves a specific action. Verify a disallowed tool cannot run.

## V4 — Automate and operate workflows

- [ ] Publish versioned workflows through scoped API keys, signed webhooks and schedules with time zones.
- [ ] Deduplicate trigger deliveries, limit concurrent runs and define missed-schedule behavior.
- [ ] Add notifications, audit history, cost reporting and redacted Langfuse traces.
- [ ] Expand the LiteLLM provider catalog and add workspace spending controls.
- [ ] Harden the existing deployment with migration, backup, restore and worker recovery checks.
- [ ] Cover critical browser flows with Playwright and run automated checks through GitHub Actions.

**V4 demo** — Run a scheduled report and invoke a workflow through an authenticated endpoint. Replay a webhook and verify it creates only one run.

## V5 — Extend based on real usage

- [ ] Add opt-in long-term memory through LangGraph Store, with tenant scoping, retention and deletion controls.
- [ ] Add pgvector for semantic retrieval, document ingestion and Cloudflare R2 for files when needed.
- [ ] Evaluate custom remote MCP onboarding with network isolation, destination validation and OAuth controls before opening a marketplace.
- [ ] Explore subworkflows, dynamic delegation, integration events and DeepEval evaluations.

**V5 decision** — Pick one extension that solves a measured user problem and define its acceptance test before implementation.

## Architecture decisions

| Area | Choice |
| --- | --- |
| Application | Modular monolith with one development command for the API and worker, plus a separate frontend terminal |
| Frontend | Next.js, TypeScript, Tailwind CSS, shadcn/ui and npm |
| Editor | React Flow, Zustand for canvas state, TanStack Query for API state |
| Backend | FastAPI, Pydantic, SQLAlchemy, Alembic and uv |
| Persistence | Neon PostgreSQL for the app, checkpoints and DBOS. Automated tests use isolated databases. |
| Agents and tools | LiteLLM for model calls, LangChain and FastMCP for future tool integrations |
| Workflow runtime | LangGraph handles routing, interrupts, state and PostgreSQL checkpoints |
| Background jobs | DBOS handles queueing, worker recovery and scheduling |
| Monitoring | Application-owned execution events over SSE, optional Langfuse traces |

Keep business records separate from framework-managed checkpoint and job tables. DBOS jobs advance a graph to its next stopping point. Avoid duplicating node orchestration in DBOS. Checkpoints alone cannot guarantee exactly-once external writes.

### Data model as features arrive

- **V1** — Workspaces, agents, workflow definitions, immutable run snapshots, executions, node executions, events, approvals and tool operations.
- **V2–V3** — Memberships, projects, agent and workflow versions, connections, encrypted credentials, discovered tools and permissions.
- **V4–V5** — Triggers, API keys, usage records, audit logs, memory namespaces and documents.

### Scope boundaries

No arbitrary uploaded code, executable condition expressions or user-provided shell commands. Avoid extra queues, microservices and vector infrastructure until a demonstrated need arises. Use PR review, research reports and customer support as sample workflows while keeping the runtime generic.
