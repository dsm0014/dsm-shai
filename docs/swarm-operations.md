<!-- input: docs/swarm-operations.md -->
# Swarm operations runbook

## 1. Check status
- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan` plans a task.
- `make swarm-run` runs one.

## 3. Stop
- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- For an emergency stop, run `make hermes-pause REASON=<reason>`. To lift it, run `make hermes-resume`.
- To resume the maintainer, run `make maint-resume`.

## 4. Kill switches
- Disable repo work: set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap. Disabled value: [disabled value: to be filled in by maintainer].
- Disable one repo: set that repo's mode in the maintainer's `repos.yaml` to the disabled mode. Location of `repos.yaml`: [repos.yaml location: to be filled in by maintainer]. Disabled mode name: [disabled mode: to be filled in by maintainer].
- Stop the swarm touching a repo: remove the repo from the allowlists. Allowlist location: [allowlist location: to be filled in by maintainer].

## 5. Audit and digest
- Audit log: [audit location: to be filled in by maintainer]
- Digest: [digest location: to be filled in by maintainer]

## 6. Failed or closed swarm pull requests
A failed or closed swarm PR is never force-pushed. It is not repaired by force-pushing. A task that keeps failing is marked `[needs-owner]` by the maintainer.
