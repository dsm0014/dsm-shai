# Swarm operations runbook

## 1. Check status
- `make swarm-status`: see what the swarm is doing.
- `make maint-status`: see what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan`: plan a task without running it.
- `make swarm-run`: run one task.

## 3. Stop
- `make swarm-stop`: stop the swarm.
- `make maint-suspend`: suspend the maintainer.
- `make hermes-pause REASON=<reason>`: emergency stop. Give the reason.
- `make hermes-resume`: lift the emergency stop.
- `make maint-resume`: resume the maintainer.

## 4. Kill switches
- Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to its off value. TBD: confirm the off value.
- Set a repo's mode in the maintainer's `repos.yaml` to its disabled mode. TBD: confirm the disabled mode and the `repos.yaml` path.
- Remove a repo from the allowlists to stop it entirely. TBD: confirm the allowlist locations.

## 5. Audit and digest
- Audit log: TBD: confirm the location of the audit log and the digest.
- Digest: TBD: confirm the location of the audit log and the digest.

## 6. Failed or closed swarm pull requests
- The swarm never force-pushes.
- A failed or closed swarm PR means the task did not land. It needs no force fix.
- The maintainer marks a task that keeps failing with `[needs-owner]`. A human must take it over.
