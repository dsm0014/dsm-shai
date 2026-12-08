# Swarm operations runbook

This page covers the commands for checking, running, stopping, and disabling the swarm and the maintainer. Use only the commands listed here.

## 1. See what the swarm and the maintainer are doing

- `make swarm-status` shows the swarm's current state.
- `make maint-status` shows the maintainer's current state.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs the planned task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. Resume it with `make maint-resume`.
- `make hermes-pause REASON="<reason>"` is the emergency stop. Give a short reason in place of `<reason>`.
- `make hermes-resume` lifts the emergency stop.

## 4. Kill switches

Use these to disable work without using the commands above.

- Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap. **Valid values: TO BE FILLED IN AND CONFIRMED before anyone relies on this switch.**
- Set a repo's mode in the maintainer's `repos.yaml`. **Valid mode values: TO BE FILLED IN AND CONFIRMED before anyone relies on this switch.**
- Remove a repo from the allowlists. **Allowlist locations: TO BE FILLED IN AND CONFIRMED.**

## 5. Audit and digest

The audit and the digest are kept in locations that are not yet recorded on this page. **The exact locations must be filled in and confirmed before anyone relies on them.** Do not infer them from other files.

## 6. Failed or closed swarm pull requests

- A swarm pull request is never force-pushed. If one fails or is closed, do not rewrite its branch.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`. A task with this label needs a human owner to decide the next step.
