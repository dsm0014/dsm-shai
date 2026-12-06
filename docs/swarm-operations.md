# Swarm operations runbook

Keep this page short. Run the commands from the repository root.

## 1. Status

- See what the swarm is doing: `make swarm-status`
- See what the maintainer is doing: `make maint-status`

## 2. Run or plan one task

- Plan a task: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Resume the maintainer: `make maint-resume`
- Emergency stop: `make hermes-pause REASON="<why>"` (REASON is required)
- Lift the emergency stop: `make hermes-resume`

## 4. Kill switches

Use any one of these to stop work without a full stop:

- (a) Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- (b) Set a repo's mode to stop work on that repo in the maintainer's `repos.yaml` (`repos.yaml` is not linked here).
- (c) Remove the repo from the allowlists.

## 5. Audit and digest

The audit log and the digest are written by the maintainer. This runbook does not confirm their paths. Find the paths in the maintainer's configuration before you rely on them.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is never force-pushed. Leave its branch as it is.
- When a task keeps failing, the maintainer marks it `[needs-owner]`. Treat that marker as a request for a human to take over the task.
