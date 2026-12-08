Source: `docs/swarm-operations.md` (input for this step; the file is new)

# Swarm operations runbook

## 1. Status
- `make swarm-status`: see what the swarm is doing.
- `make maint-status`: see what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan`: plan a task.
- `make swarm-run`: run a task.

## 3. Stop
- `make swarm-stop`: stop the swarm.
- `make maint-suspend`: suspend the maintainer.
- Emergency stop: `make hermes-pause REASON=<reason>`.
- Lift the emergency stop: `make hermes-resume`.
- Resume the maintainer: `make maint-resume`.

## 4. Kill switches
- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- Set a repo's mode in the maintainer's `repos.yaml` to `disabled` or `read-only`.
- Remove the repo from the allowlists.

## 5. Audit and digest
- Audit log location: [maintainer to fill in]
- Digest location: [maintainer to fill in]

## 6. Failed or closed swarm pull requests
- A failed or closed swarm PR is not an error to fix by force.
- Swarm branches are never force-pushed.
- When a task keeps failing, the maintainer marks it `[needs-owner]`. A human owner must pick it up.
