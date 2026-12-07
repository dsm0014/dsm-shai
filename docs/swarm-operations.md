# Swarm operations runbook

## 1. See status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans one task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON=<reason>` is the emergency stop. It requires a reason.
- `make hermes-resume` lifts the emergency stop.
- `make maint-resume` resumes the maintainer.

## 4. Kill switches

- (a) Set `SWARM_REPO_WORK` in the swarm-env ConfigMap to disable repo work.
- (b) Set the repo's mode to disabled in the maintainer's `repos.yaml`.
- (c) Remove the repo from the allowlists.

## 5. Audit and digest

- The audit log is at <audit-path>.
- The digest is at <digest-path>.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request means the task did not land. Swarm branches are never force-pushed, so the swarm never overwrites an existing branch. When a task keeps failing, the maintainer marks it `[needs-owner]`, and a person must take it over.
