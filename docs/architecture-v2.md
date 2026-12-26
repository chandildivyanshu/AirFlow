# AirFlow V2 architecture and requirements

## Decision

AirFlow is a portfolio project for configuring reusable agents, connecting their
tools, building a small workflow and chatting with a selected agent. The goal
is a complete, demonstrable journey. Keep the modular monolith, Neon and the
existing execution stack. Build the editor and chat experience in AirFlow.
Defer general-purpose automation infrastructure until the core journey works.

This is a design document. The proposed features below are not implemented
merely by being listed here. ROADMAP.md tracks delivery.

## System view

~~~text
Next.js workspace
  ├─ React Flow editor → FastAPI → PostgreSQL workflow versions
  └─ Agent chat → FastAPI → PostgreSQL conversations and messages
                       └─ Run + job → DBOS worker → LangGraph
                                                    ├─ LiteLLM
                                                    └─ Composio
Run events → PostgreSQL → authenticated SSE → workspace
Clerk session → FastAPI verification → workspace authorization
~~~

The identity path is a planned requirement for shared access. Until it is
implemented, the application remains private and local.

## Current starting point

- FastAPI, SQLAlchemy, Alembic and Neon hold workspace, agent, workflow and run
  records. Agent configuration includes instructions, model and tool grants.
- Composio supplies native toolkits and managed connections. AirFlow stores
  account references and grants. Its tool catalog is cached in PostgreSQL.
  Current external tools are restricted to those marked read-only.
- LiteLLM calls models. LangGraph checkpoints runs and handles approval
  interrupts. DBOS advances work through the existing worker and outbox.
  SSE exposes persisted run events.
- The repository has a version 2 graph schema and the React Flow dependency.
  The current API creates the fixed template, the runtime compiles the version
  1 sequence, and the displayed workflow is a fixed sequence. Editing,
  publication and multi-agent execution need to be connected end to end.
- There is no persisted chat model or authenticated user boundary today.
  The app is local and single-user. Keep it private until isolation is added.

## Reference platforms

| Reference | Useful pattern | AirFlow decision |
| --- | --- | --- |
| [n8n workflow components](https://docs.n8n.io/build/understand-workflows/workflow-components.md) and [memory](https://github.com/n8n-io/n8n-docs/blob/main/docs/build/integrate-ai/understand-ai-components/how-memory-works.md) | Connected nodes, execution inspection and conversation history. | Borrow the canvas and run inspector. Skip its broad integration and trigger catalog. |
| [LangSmith Studio](https://docs.langchain.com/langsmith/studio) and [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) | Inspect graph state, interact with agents and debug threads. | Keep LangGraph as runtime. Studio is a development and debugging interface for Agent Server, which is an optional reference for us. No additional Agent Server is required. |
| [React Flow interactivity](https://reactflow.dev/learn/concepts/adding-interactivity) and [save/restore](https://reactflow.dev/examples/interaction/save-and-restore) | Controlled nodes and edges, editing and restoring a canvas. | Use the existing React Flow dependency. Validate executable graphs on the backend. Keep layout separate from execution semantics. |
| [Dify conversation variables](https://docs.dify.ai/en/cloud/use-dify/nodes/variable-assigner) | Distinguishes session-persistent conversation variables from per-run variables. | Offer agent chat with saved history. Keep workflow run state separate from chat history. |
| [Clerk organizations](https://clerk.com/docs/guides/organizations/overview) and [session verification](https://clerk.com/docs/guides/sessions/manual-jwt-verification) | Hosted sign-in and verifiable sessions, with optional organizations for shared workspaces. | Use Clerk for sign-in. Start with personal workspace ownership. Add team membership only if a demo needs it. |

## 1. Visual workflow builder

The user creates a workflow, drags nodes onto a React Flow canvas, selects saved
agents, connects the nodes and saves a draft. Each agent keeps its own model,
instructions and granted Composio tools. Show validation errors beside the
canvas. Publish a valid draft, then run a published version with an input.
Inspect the current node, output, tool calls, latency and usage.

Start with one sequential path containing Start, Agent, Approval, Save result
and End nodes. Allow multiple Agent nodes. Agent nodes use their granted tools
through the existing tool-calling runtime. The Save result node is a built-in
action. Keep external write actions out of this milestone. An approval gates
the latest agent output before saving it. Rejecting ends the run without saving.
Support text input from the start or an earlier agent output, with validated
field mapping for JSON output where needed.

Store draft definition and canvas layout separately. Publishing validates one
start and end, unique IDs, valid references, reachability, no cycles or
branches, compatible input mappings, workspace ownership and the approval
gate. Store an immutable published version. Snapshot each selected agent's
configuration, credential reference and tool grants when starting a run.
Recheck current permission and connection status before each tool invocation.
Edits must never change an in-flight run.

Extend the existing graph compiler to construct LangGraph nodes and edges
from the validated definition. Record output and usage per node, since the
current single-agent output cache cannot distinguish multiple agents. Keep
one checkpoint thread per run and reuse DBOS recovery, SSE events and approval
handling. Make replay safe for completed nodes and saved results. Keep the
existing version 1 workflow readable and runnable during migration.

Acceptance demo — Build a research agent followed by a writing agent, approve
the draft and save the result. Reopen the editor after refresh. Restart the
worker while approval is pending, then approve and verify one saved result.
Reject another run and verify nothing is saved.

## 2. Agent chat

The user opens Chat and starts or reopens a conversation. An agent picker
selects the workspace agent for each turn. The last selected agent is the
default for the next turn. Show which agent answered each message, along with
running state, tool activity and errors. A chat turn is a durable run using the
same agent execution and tool permission checks as workflows. Use a single-agent
graph without the save-result template. Existing read-only tool limits still
apply. Natural language requests go to the explicitly selected agent.

Store application history in Neon PostgreSQL using conversation and message
tables. A conversation has an ID, workspace ID, owner user ID, default agent ID,
title and timestamps. A message has a conversation ID, ordered sequence,
role, content, status, timestamp and optional agent and run IDs. Link each turn to its
run and event stream. Store user messages and enqueue the run atomically
using an idempotency key. Permit one active turn per conversation initially.
Persist the final assistant message once on completion. Expose retry for
failed turns without duplicating completed messages.

Proposed API operations include listing and creating conversations, listing
messages, submitting a message with an agent ID and idempotency key, and
deleting a conversation. Return the linked run ID on submission so the
existing event stream can show progress. Direct agent runs need an explicit
run kind and an optional workflow reference. Keep workflow runs unchanged.

Use a bounded recent history as model context with the agent instructions.
Snapshot the context for each turn so a restart sees the same input. Apply
message and token limits and surface truncation. Do not include credentials
or raw tool payloads in chat history. Stream status and the final reply over
the existing run event mechanism first. Token-by-token streaming can follow
if the selected provider and recovery behavior support it. Add conversation
deletion and a clear retention policy before shared use.

Changing the selected agent does not grant it the previous agent's tools.
Pass only the visible conversation messages within the context budget. Keep
each agent's instructions and tool grants separate.

For local development before Clerk is added, use a single explicit local owner
and keep the API private. The identity milestone must migrate or import these
records deliberately before enabling shared access.

LangGraph checkpoints are execution recovery state for each run. They are
not the chat transcript. A LangGraph Store for cross-conversation memory is
optional and deferred. Ordinary chat continuity needs no vector database.

## 3. Identity and isolation

Use Clerk in Next.js for sign-up, sign-in and session management. The FastAPI
backend must verify session JWTs for signature, issuer, expiry and configured
authorized parties. Validate audience when configured. Never trust a user ID
or workspace ID supplied by the browser as proof of access.

Map the verified Clerk subject to an application user. Start with personal
workspaces owned by that user. Query all resources through the authorized
workspace and restrict chat histories to their owner. Apply the same checks to
agent and workflow IDs, runs, approvals, SSE streams, credentials, Composio
connections and tool operations. Workers use trusted ownership in the stored
run snapshot and recheck permissions where required. The Composio API key stays
server-side. Connected accounts are workspace-owned in this version.

Use authenticated fetch streaming for SSE if bearer tokens are needed. Do not
put tokens in URLs. Test two users against every resource family and event
stream, including guessed IDs. Define an explicit local-data claim or import
process for existing workspaces. Never assign existing data to the first
public user automatically. Keep shared deployment disabled until this gate
passes. Teams, invitations and custom roles are deferred.

## 4. Vectors and memory

PostgreSQL already handles exact records, history, filters and ownership.
[pgvector](https://github.com/pgvector/pgvector) adds vector similarity search
for embeddings. It becomes useful when
users need to retrieve semantically related passages from a document corpus
or opt into long-term memory across conversations. It adds embedding generation,
indexing, deletion and access-control work. It does not solve chat history or
workflow recovery.

Defer pgvector, document ingestion and long-term memory. If a later demo needs
document retrieval, first add a small workspace-scoped document and chunk
model, an embedding provider, a pgvector index and retrieval filters. Verify
relevance and cross-workspace isolation before exposing it.

## Boundaries and delivery

Keep one application and its existing worker. Use the existing database,
React Flow, LangGraph, DBOS, LiteLLM and Composio. Avoid adding n8n, Dify,
LangSmith Agent Server, Redis, Kafka or a separate vector service for this
milestone. The platform still needs its own authorization checks even when
Clerk or Composio handles authentication.

Defer branching, parallel joins, external write actions, autonomous delegation,
arbitrary code, custom MCP servers, schedules and public API publishing.
After the core demo, choose one small trigger or retrieval feature based on
actual usage. Keep provider secrets and sensitive tool data out of prompts,
logs and browser responses wherever possible. Review provider access before
granting tools and enforce time, token and tool-call limits.

Suggested order

1. Complete sequential workflow editing, publication and execution.
2. Add private local agent chat with durable messages and runs.
3. Add Clerk ownership checks and isolation before any shared deployment.
4. Verify restart, cross-user denial and the complete portfolio demo.
