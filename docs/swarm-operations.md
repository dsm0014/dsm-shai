# Swarm Operations Runbook

Keep this page open during any swarm or maintainer intervention. Run commands from the repository root.

## 1. Status

1. Check the swarm: `make swarm-status`
2. Check the maintainer: `make maint-status`

## 2. Run or plan one task

1. Plan a single task without executing it: `make swarm-plan`
2. Run the planned task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop (halts all automation), with a reason: `make hermes-pause REASON=<reason>`
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer after a suspend: `make maint-resume`

## 4. Kill switches

Use these when a make target is not enough. Each one stops work at its own layer.

- **Disable all repo work:** in the `swarm-env` ConfigMap, set `SWARM_REPO_WORK` to `disabled`.
- **Turn off one repo:** in the maintainer's `repos.yaml`, set that repo's `mode` to `TODO: confirm the value that disables a repo`.
- **Block all work on one repo:** remove the repo from the allowlists.

## 5. Audit and digest

- Audit log location: `TODO: audit log path, not yet confirmed`
- Digest location: `TODO: digest path, not yet confirmed`

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR means the task did not land. Treat the task as not done.
- Swarm branches are never force-pushed. Do not force-push one to "fix" it; open a new attempt instead.
- If a task keeps failing, the maintainer labels it `[needs-owner]`. A human owner must decide the next step before the task runs again.
