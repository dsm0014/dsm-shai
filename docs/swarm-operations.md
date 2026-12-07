# Swarm operations runbook

Operator reference for the swarm and the maintainer. Use only the make targets listed here.

## 1. See status

- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan`: plans a task without running it.
- `make swarm-run`: runs one task.

## 3. Stop

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- `make hermes-pause REASON=<reason>`: emergency stop. A REASON is required.
- `make hermes-resume`: lifts the emergency stop.
- `make maint-resume`: resumes the maintainer.

## 4. Kill switches

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- Set a repo's mode in the maintainer's `repos.yaml`.
- Remove a repo from the allowlists.

## 5. Audit and digest

The swarm produces an audit and a digest. Their locations are not recorded in this runbook. The maintainer must confirm the paths before anyone relies on them.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is never force-pushed.
- The maintainer marks a task that repeatedly fails with the label `[needs-owner]`.
