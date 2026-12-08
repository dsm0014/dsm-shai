# Swarm operations runbook

Use this page to check, run, stop, and roll back the swarm and the maintainer.

## 1. Status

- Check the swarm: `make swarm-status`
- Check the maintainer: `make maint-status`

## 2. Run or plan one task

- Plan a task first: `make swarm-plan`
- Then run it: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop (REASON is required): `make hermes-pause REASON=...`
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer: `make maint-resume`

## 4. Kill switches

- Turn off swarm repo work: set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- Stop one repo in the maintainer: set its mode in the maintainer's `repos.yaml` to `observe`. Valid modes are `observe`, `merge`, and `merge-and-run`.
- Remove one repo from access: remove it from `SWARM_ALLOWED_REPOS` and from `MAINT_ALLOWED_REPOS`.

## 5. Audit and digest

- The audit log and the digest are described in the maintainer's documentation in this repository. This runbook gives no file paths for them.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm PR means the task did not land.
- If a task keeps failing, the maintainer marks it `[needs-owner]`.
