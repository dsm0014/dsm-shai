# Swarm operations runbook

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON="<why>"` is the emergency stop. Set `REASON` to a short explanation.
- `make hermes-resume` lifts the emergency stop set by `make hermes-pause`.
- `make maint-resume` resumes the maintainer after `make maint-suspend`.

## 4. Kill switches

Use these to stop swarm work on one repo or on all repos. Each one takes effect without changing code.

- (a) Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap. This stops swarm repo work everywhere.
- (b) Set a repo's mode to `off` in the maintainer's `repos.yaml`. This stops work on that repo only.
- (c) Remove the repo from the allowlists. The location of the allowlists is set in the configuration.

## 5. Audit and digest

- The audit log records the swarm's actions. Its location is set in the configuration.
- The digest is a summary of recent swarm and maintainer activity. Its location is set in the configuration.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is never force-pushed. Do not rewrite its branch.
- A task that keeps failing is marked `[needs-owner]` by the maintainer.
- When a maintainer sees a `[needs-owner]` PR, they should review the failure, then hand the task to a named owner or close the PR. A new attempt starts on a new branch.
