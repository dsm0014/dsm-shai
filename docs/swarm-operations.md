# Swarm operations runbook

## 1. See status

- Swarm: `make swarm-status`
- Maintainer: `make maint-status`

## 2. Run or plan one task

- Plan a task: `make swarm-plan`
- Run one task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`, and resume it with `make maint-resume`
- Emergency stop: `make hermes-pause REASON=...`. Lift it with `make hermes-resume`.

## 4. Kill switches

- Set `SWARM_REPO_WORK` in the swarm-env ConfigMap.
- Change a repo's mode in the maintainer's repos.yaml.
- Remove a repo from the allowlists.

## 5. Audit and digest

The swarm writes an audit log and a digest. This runbook does not yet record their paths. Confirm the locations with the owner before relying on them.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land.
- The maintainer marks a task that keeps failing with `[needs-owner]`. A person must take over that task.
