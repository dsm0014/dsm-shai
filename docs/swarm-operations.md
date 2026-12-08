# Swarm operations runbook

## 1. See status

- `make swarm-status` shows the swarm.
- `make maint-status` shows the maintainer.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- Emergency stop: `make hermes-pause REASON=<why>`. Lift it with `make hermes-resume`.
- Resume the maintainer with `make maint-resume`.

## 4. Kill switches

- Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to its disabling value. The value is not stated in this runbook, so confirm it before relying on it.
- Set a repo's mode in the maintainer's `repos.yaml` to the disabled mode.
- Remove a repo from the allowlists.

## 5. Audit and digest

- The swarm audit log and digest are kept in: see the swarm audit log and digest.
- Paths need confirming.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed PR means the task did not land. Re-plan or review it before retrying.
- The maintainer marks a task that keeps failing with `[needs-owner]`.
