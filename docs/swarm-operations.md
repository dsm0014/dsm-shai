# Swarm Operations Runbook

One-page guide for operating the swarm and the maintainer. Run commands from the repo root.

## 1. See status

- Swarm: `make swarm-status`
- Maintainer: `make maint-status`

## 2. Run or plan one task

- Plan a task: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop

| Action | Command |
|---|---|
| Stop the swarm | `make swarm-stop` |
| Suspend the maintainer | `make maint-suspend` |
| Emergency stop (all work) | `make hermes-pause REASON=<reason>` |
| Lift the emergency stop | `make hermes-resume` |
| Resume the maintainer | `make maint-resume` |

## 4. Kill switches

Use these when you need to stop repo work without using the Make targets above.

- **Disable repo work in the swarm:** set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to disable repo work.
- **Stop one repo in the maintainer:** set that repo's `mode` in the maintainer's `repos.yaml` to a mode that stops work. The valid mode values are defined in the repo docs, not here.
- **Remove a repo from the allowlists:** remove the repo from the allowlists so the swarm and maintainer no longer act on it.

## 5. Audit and digest

The audit log and digest locations are described in the repo docs. Check there for their paths.

## 6. Failed or closed swarm pull request

- A failed or closed swarm pull request is never force-pushed. Leave it as it is.
- If a task keeps failing, the maintainer marks it `[needs-owner]`.
- A human owner decides the next step for any `[needs-owner]` task.
