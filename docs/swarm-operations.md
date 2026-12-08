# Swarm operations runbook

## 1. Observe

- Swarm state: `make swarm-status`
- Maintainer state: `make maint-status`

## 2. Run or plan one task

- Plan a task: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop of everything: `make hermes-pause REASON=<why>`
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer: `make maint-resume`

## 4. Kill switches

- Disable swarm repo work: set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- Stop one repo: set its mode in the maintainer's `repos.yaml` to `observe`.
- Block one repo: remove it from the allowlists.

## 5. Audit and digest

The swarm and the maintainer write the audit log and the digest. Check their current locations before relying on them.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land. Do not force it through.
- When a task repeatedly fails, the maintainer marks it `[needs-owner]` so a human can take it over.
