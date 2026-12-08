# Swarm operations runbook

## 1. Check status
- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task
- `make swarm-plan` plans a task.
- `make swarm-run` runs it.

## 3. Stop
- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON=...` is the emergency stop. `REASON` is required.
  - TODO (maintainer): list the accepted `REASON` values, or name the exact target that defines them.
- `make hermes-resume` lifts the emergency stop.
- `make maint-resume` resumes the maintainer.

## 4. Kill switches
- Disable swarm repo work: set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap.
  - TODO (maintainer): give the value that disables work, and the file path of the `swarm-env` ConfigMap.
- Stop work on one repo: set that repo's mode in the maintainer's `repos.yaml`.
  - TODO (maintainer): give the path to `repos.yaml`.
- Block a repo entirely: remove it from the allowlists.
  - TODO (maintainer): give the paths to the allowlist files.

## 5. Audit and digest
- Audit log: TODO (maintainer): fill in the exact path.
- Digest: TODO (maintainer): fill in the exact path.

## 6. Failed or closed swarm pull requests
- A failed or closed swarm pull request is never force-pushed.
- A maintainer marks a task that repeatedly fails with the label `[needs-owner]`.
