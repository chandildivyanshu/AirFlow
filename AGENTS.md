# Project development roles

Apply these instructions throughout all versions of this project. They govern development sessions, not the agents customers configure in the platform.

- Use `gpt-6.3-astra` at `low` reasoning effort (Light) for supervision. The supervisor plans work, designs architecture, delegates implementation, reviews changes and verifies results. The supervisor never writes or edits code.
- Delegate all code writing and edits, including tests, scripts, migrations, configuration and review fixes, to `gpt-6-luna` workers at `max` reasoning effort. Explicitly select the model and effort when spawning each worker with a fresh context. Provide the relevant requirements, scope and acceptance criteria.
- Review worker changes and test results. Route any corrections back to Luna. The supervisor may maintain planning documents and run verification commands.
- If the requested models or effort levels are unavailable, tell the user before substituting. Do not silently fall back to supervisor-written code.

Use ROADMAP.md to track the current milestone.

## V1 delivery

- Use a single branch named `feature/v1` for V1 work. Create or switch to it before implementation. Commit only when the user explicitly requests that checkpoint. Do not automatically push or merge.
- Target the first deployment once minimal V1 is ready. Wait for the user to choose the hosting platform before configuring a provider or deploying.
