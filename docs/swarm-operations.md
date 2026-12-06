# Swarm operations runbook

One-page guide for operating the swarm and the maintainer. File paths that are not confirmed here are described by name only.

## 1. Check status
- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan`: plans a task.
- `make swarm-run`: runs one task.

## 3. Stop
- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- Emergency stop: `make hermes-pause REASON=<reason>`. This pauses everything and records the reason.
- Lift the emergency stop: `make hermes-resume`.
- Resume the maintainer: `make maint-resume`.

## 4. Kill switches
Each switch is independent. Apply the one you need.
- (a) Set `SWARM_REPO_WORK` to its disabled value in the `swarm-env` ConfigMap. Confirm the accepted value in that ConfigMap before you use it.
- (b) Set the repo's mode in the maintainer's `repos.yaml` to a disabling value. Confirm the value in that file. The modes observe, merge, and merge-and-run do not disable a repo.
- (c) Remove the repo from the allowlists.

The `swarm-env` ConfigMap and the maintainer's `repos.yaml` are in the repository. Exact paths are not recorded in this runbook; search for the names.

## 5. Audit log and digest
The audit log and the digest are not at a path confirmed in this runbook. To find them, search the repository for the audit log and digest files.

## 6. Failed or closed swarm pull requests
- Swarm pull requests are never force-pushed. A failed or closed swarm PR means that attempt did not land.
- When a task fails repeatedly, the maintainer marks it `[needs-owner]`. A human must take over that task.
