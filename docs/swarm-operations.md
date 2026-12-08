# Swarm operations runbook

One-page runbook for operating the swarm and the maintainer. Run the commands from the repository root.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows the state of the maintainer.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs a task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. Resume it with `make maint-resume`.
- `make hermes-pause REASON=<reason>` is the emergency stop. `REASON` is required. Give a short, specific reason, such as the incident or the observed fault. Check the Makefile for accepted values.
- `make hermes-resume` lifts the emergency stop.

## 4. Kill switches

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap to stop swarm work.
- Set a repo's mode in the maintainer's `repos.yaml` to stop work on that repo.
- Remove a repo from the allowlists to stop work on it.

## 5. Audit and digest

Location: see the maintainer configuration.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm PR means the task did not land and needs review.
- The maintainer marks a task that fails repeatedly with `[needs-owner]`.
