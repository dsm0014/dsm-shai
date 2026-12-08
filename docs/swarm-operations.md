# Swarm operations runbook

One-page guide for operating the swarm and the maintainer. Use only the commands listed here.

## 1. Status

- See what the swarm is doing: `make swarm-status`
- See what the maintainer is doing: `make maint-status`

## 2. Run or plan one task

- Plan a task without running it: `make swarm-plan`
- Run one task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop: `make hermes-pause REASON="short reason"`
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer: `make maint-resume`

## 4. Kill switches

- **Swarm-wide:** the `SWARM_REPO_WORK` key in the `swarm-env` ConfigMap. Set it to the value that disables repo work, as documented in that ConfigMap.
- **Per repo:** the repo's `mode` in the maintainer's `repos.yaml`.
- **Per repo, permanent:** remove the repo from the allowlists.

## 5. Audit and digest

The audit log and the digest are not linked here. Their paths have not been verified in this repository. Confirm their locations before relying on this section.

## 6. Failed or closed swarm pull requests

- The swarm never force-pushes.
- When a task keeps failing, the maintainer marks it `[needs-owner]`.
- A failed or closed swarm pull request means the task did not land. A human must decide what happens next.
