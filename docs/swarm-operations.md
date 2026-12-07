# Swarm operations runbook

## 1. Seeing status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Running or planning one task

- Run `make swarm-plan` to plan a task without running it.
- Run `make swarm-run` to run a task.

## 3. Stopping

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- `make hermes-pause REASON=<reason>` is the emergency stop. A `REASON` is required. `make hermes-resume` lifts it.

## 4. Kill switches

- Set `SWARM_REPO_WORK` to `disabled` in the `swarm-env` ConfigMap.
- Set a repo's mode to its disabled value in the maintainer's `repos.yaml`. Confirm the exact value with the maintainer.
- Remove a repo from the allowlists.

## 5. Audit and digest

Audit and digest location: to be confirmed by the maintainer

## 6. Failed or closed swarm pull requests

The swarm never force-pushes over a failed or closed swarm pull request. The maintainer marks a task that repeatedly fails with `[needs-owner]`.
