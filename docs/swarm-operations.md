# Swarm operations runbook

Use this page to check, run, stop, and audit the swarm. Run the commands from the repository root.

## 1. Check status

1. `make swarm-status` shows what the swarm is doing.
2. `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

1. `make swarm-plan` plans a task without running it.
2. `make swarm-run` runs one task.

## 3. Stop

1. `make swarm-stop` stops the swarm.
2. `make maint-suspend` suspends the maintainer.
3. `make hermes-pause REASON=<reason>` is the emergency stop. A reason is required.
4. `make hermes-resume` lifts the emergency stop.
5. `make maint-resume` resumes the maintainer.

## 4. Kill switches

- To stop swarm repo work, set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- To stop work on one repo, set that repo's `mode` to its off or read-only value in the maintainer's `repos.yaml`.
- To stop the swarm from touching a repo, remove that repo from the allowlists.

## 5. Audit and digest

- Audit log: <location to be filled in by the maintainer>
- Digest: <location to be filled in by the maintainer>

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request is left as it is. Do not rebase over it or overwrite it.
- If the maintainer marks a task `[needs-owner]`, the task has failed repeatedly. A human owner must take it before the swarm retries it.
