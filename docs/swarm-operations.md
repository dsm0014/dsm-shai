# Swarm operations runbook

## 1. Check status
- See what the swarm is doing: `make swarm-status`
- See what the maintainer is doing: `make maint-status`

## 2. Run or plan one task
- Plan a task: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop
- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop (REASON is required): `make hermes-pause REASON=<reason>`
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer: `make maint-resume`

## 4. Kill switches
- Disable swarm repo work: set `SWARM_REPO_WORK` to `disabled` in the swarm-env ConfigMap.
- Stop work on one repo: set that repo's mode in the maintainer's `repos.yaml`.
- Block a repo: remove it from the allowlists.

## 5. Audit and digest
- Audit log: the maintainer must fill in this path.
- Digest: the maintainer must fill in this path.

## 6. Failed or closed swarm pull requests
- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land. Review it before retrying.
- The maintainer marks a task that keeps failing with `[needs-owner]`.
