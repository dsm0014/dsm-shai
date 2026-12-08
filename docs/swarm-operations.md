# Swarm operations runbook

Input: docs/swarm-operations.md

## 1. Check status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task.
- Run `make swarm-run` to run one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- Emergency stop: run `make hermes-pause REASON=<reason>`. `REASON` is required.
- `make hermes-resume` lifts the pause.

## 4. Kill switches (in order of reach)

- (a) Turn off swarm repo work by setting `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to its off value (TODO: confirm value).
- (b) Set a repo's mode in the maintainer's `repos.yaml` (TODO: confirm path).
- (c) Remove the repo from the allowlists (TODO: confirm allowlist paths).

## 5. Audit and digest

- Audit log: TODO: confirm path.
- Digest: TODO: confirm path.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land as-is and needs review.
- When a task keeps failing, the maintainer marks it `[needs-owner]`. A human owner must take it from there.
