# Swarm operations runbook

## 1. Status
- Swarm: `make swarm-status`
- Maintainer: `make maint-status`

## 2. Run or plan one task
- Plan: `make swarm-plan`
- Run: `make swarm-run`

## 3. Stop
- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Resume the maintainer: `make maint-resume`
- Emergency stop: `make hermes-pause REASON=<reason>`
- Lift the emergency stop: `make hermes-resume`

## 4. Kill switches
Any one of these halts swarm work on a repo:
- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- Set the repo's `mode` to `off` or `paused` in the maintainer's `repos.yaml`.
- Remove the repo from the allowlists.

## 5. Audit and digest
- The audit log and the digest record swarm and maintainer activity.
- Check them for history.
- Exact locations are not listed here. Confirm them in the repository before relying on this runbook.

## 6. Failed or closed swarm PRs
- A failed or closed swarm PR is not an error to fix by force.
- Swarm branches are never force-pushed.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must decide the next step.
