# Swarm operations runbook

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans one task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- `make hermes-pause REASON=...` is the emergency stop. `REASON` is required.
- `make hermes-resume` lifts the emergency stop.

## 4. Kill switches

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- Set a repo's mode in the maintainer's `repos.yaml` to disable that repo.
- Remove a repo from the allowlists to stop work on it.

## 5. Audit and digest

The audit log and the digest are where the operator reviews what the swarm and the maintainer did. Their locations are not recorded in this runbook.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is not a bug to fix by force. Swarm branches are never force-pushed. The maintainer marks a task that repeatedly fails with `[needs-owner]`, which means a human must decide the next steps.
