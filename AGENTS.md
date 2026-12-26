# Project development roles

Apply these instructions throughout all versions of this project. They govern development sessions, not the agents customers configure in the platform.

- Use `gpt-6-luna` at `max` reasoning effort as the sole orchestrator for now.
- The orchestrator plans work, designs architecture, reviews changes and verifies results. It may maintain planning documents and run verification commands.
- The orchestrator does not write application code. When the user requests implementation workers, use `gpt-6-luna` at `max` for code changes and review their results.
- If the requested model or effort is unavailable, tell the user before substituting.

Use ROADMAP.md to track the current milestone.

## V1 delivery

- Use a single branch named `feature/v1` for V1 work. Create or switch to it before implementation. Commit only when the user explicitly requests that checkpoint. Do not automatically push or merge.
- Target the first deployment once minimal V1 is ready. Wait for the user to choose the hosting platform before configuring a provider or deploying.

## V2 delivery

- Work on `feature/v2` from the V1 checkpoint. Commit, push or merge only on explicit request.
- Use the product name AirFlow. Review the landing page and workspace design directions with the user before rolling out the redesign.
