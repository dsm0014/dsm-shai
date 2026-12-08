# Swarm operations runbook

Operator reference for the swarm and the maintainer. Confirm every `make` target against the `Makefile` before relying on it. Links are omitted because no file's existence has been confirmed.

## 1. Check status
- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan`: plans a task. Intended to plan without running it; confirm against the `Makefile`.
- `make swarm-run`: runs one task.

## 3. Stop
- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer. Undo with `make maint-resume`.
- `make hermes-pause REASON=...`: emergency stop. `REASON` is required; state why you are stopping.
- `make hermes-resume`: lifts the emergency stop.
- `make maint-resume`: resumes the maintainer.

## 4. Kill switches
- Stop repo work: set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap. The valid values are not documented here and must be confirmed before use.
- Stop maintenance on one repo: set that repo's `mode` in the maintainer's `repos.yaml`. The valid mode values must be confirmed before use.
- Exclude a repo entirely: remove it from the allowlists. The allowlist file names and locations must be confirmed.

## 5. Audit and digest
- The audit log and the digest record swarm activity. Their exact file names and locations must be confirmed before use.
- Check both after any run.

## 6. Failed or closed swarm pull requests
- A failed or closed swarm PR is not an error to fix by force.
- Swarm branches are never force-pushed.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`. A human owner must then act on it.
