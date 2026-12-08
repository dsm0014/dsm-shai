# Swarm operations runbook

## 1. Seeing status
- `make swarm-status`: see what the swarm is doing.
- `make maint-status`: see what the maintainer is doing.

## 2. Running or planning one task
- `make swarm-plan`: plan a task.
- `make swarm-run`: run one task.

## 3. Stopping
- `make swarm-stop`: stop the swarm.
- `make maint-suspend`: suspend the maintainer. Lift with `make maint-resume`.
- Emergency stop: `make hermes-pause REASON=...`. `REASON` is required, so state why you paused. Lift with `make hermes-resume`.

## 4. Kill switches
Use the narrowest switch that stops the problem, and widen only if needed.
1. **Repo mode:** set that repo's mode in the maintainer's `repos.yaml` to stop work on that repo only.
2. **Allowlists:** remove the repo from the allowlists to block it entirely.
3. **SWARM_REPO_WORK:** set it in the `swarm-env` ConfigMap to disable swarm repo work across all repos.

Narrowest first limits side effects on repos that are working correctly.

## 5. Audit and digest
The audit log and digest paths are not given in the source input. Confirm them before use.

## 6. Failed or closed swarm pull requests
- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land as-is.
- The maintainer marks a task that fails repeatedly with `[needs-owner]`. A human must take it over.

## Open items
Not given in the source input, so not listed above: the exact off value for `SWARM_REPO_WORK`, the `repos.yaml` path, the allowlist paths, the audit log path, and the digest path. Confirm each before use.
