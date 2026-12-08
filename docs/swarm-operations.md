# Swarm operations runbook

Run these from the repo root. Keep it to these steps.

## 1. Check status
- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan` plans one task.
- `make swarm-run` runs the planned task.

## 3. Stop
- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- Emergency stop of everything: `make hermes-pause REASON=<reason>`.
- Lift the emergency pause: `make hermes-resume`.
- Resume the maintainer: `make maint-resume`.

## 4. Kill switches
- Disable swarm repo work: set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap.
- Stop work on one repo: set that repo's mode in the maintainer's `repos.yaml` to stop.
- Block one repo entirely: remove it from the allowlists.

## 5. Audit and digest
- Audit log: `location: TODO confirm path`. This path needs confirming.
- Digest: `location: TODO confirm path`. This path needs confirming.

## 6. Failed or closed swarm pull requests
- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land.
- The maintainer marks a task that keeps failing with `[needs-owner]`. A human must take that task over.
