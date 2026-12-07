# Swarm operations runbook

## 1. Check status

- Run `make swarm-status` to see the swarm.
- Run `make maint-status` to see the maintainer.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- Emergency stop: `make hermes-pause REASON=<reason>`.
- Lift the emergency stop with `make hermes-resume`.
- Resume the maintainer with `make maint-resume`.

## 4. Kill switches

- (a) Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to disable repo work.
- (b) Set a repo's mode in the maintainer's `repos.yaml` to disable that repo.
- (c) Remove a repo from the allowlists to stop work on it.

## 5. Audit and digest

- The audit log and the digest are at a location: see the repository.

## 6. Failed or closed swarm pull requests

- A swarm pull request is never force-pushed.
- If a swarm pull request fails or is closed, do not retry the task by overwriting its pull request.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`.
