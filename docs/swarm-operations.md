# Swarm operations runbook

Short reference for operating the swarm and the maintainer. Use only the commands listed here.

## 1. See status

- Swarm: `make swarm-status`
- Maintainer: `make maint-status`

## 2. Run or plan one task

- Plan a task: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop: `make hermes-pause REASON=<reason>` (`REASON` is required)
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer: `make maint-resume`

## 4. Kill switches

Use any one of these to stop repository work without the make targets.

- **(a)** Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- **(b)** Set a repo's mode in the maintainer's `repos.yaml` to its disabling value. The maintainer must confirm this value.
- **(c)** Remove the repo from the allowlists.

## 5. Audit and digest

- Audit log: location not provided here. The maintainer must confirm the path.
- Digest: location not provided here. The maintainer must confirm the path.

## 6. Failed or closed swarm pull request

The swarm never force-pushes. Do not fix a failed or closed swarm PR by force-pushing. The maintainer marks a task that repeatedly fails with `[needs-owner]`.
