# Swarm operations runbook

Operations guide for the swarm and the maintainer. Items marked CONFIRM need the maintainer to verify the value before relying on it.

## 1. Seeing status

- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Running or planning one task

- `make swarm-plan`: plan one task without running it.
- `make swarm-run`: run one task.

## 3. Stopping

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- `make hermes-pause REASON="..."`: emergency stop. A REASON is required.
- `make hermes-resume`: lifts the emergency stop.
- `make maint-resume`: resumes the maintainer after a suspend.

## 4. Kill switches

Use the narrowest switch that works. Stop at the first one that applies.

1. Disable swarm repo work for all repos:
   - Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to its off value.
   - CONFIRM: the off value and the ConfigMap location (expected under `deploy/hermes/`).
2. Stop one repo:
   - In the maintainer's `repos.yaml`, set that repo's mode to its disabled mode.
   - CONFIRM: the disabled mode name and the `repos.yaml` location.
3. Block one repo entirely:
   - Remove the repo from the swarm and maintainer allowlists.
   - CONFIRM: the allowlist file names and locations.

## 5. Audit and digest

- The audit log and digest locations must be confirmed by the maintainer. No path is recorded here.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR means the swarm's attempt did not land.
- Swarm branches are never force-pushed, so history is preserved. Do not rewrite them to recover an attempt.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must then take the task.
