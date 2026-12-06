# Swarm operations runbook

## Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## Run or plan one task

- `make swarm-plan` plans one task without running it.
- `make swarm-run` runs one task.

## Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON=...` is the emergency stop. A `REASON` is required.
- `make hermes-resume` lifts the emergency stop.
- `make maint-resume` resumes the maintainer.

## Kill switches

There are three kill switches. The exact values that disable work must be confirmed by the maintainer before use.

1. The `SWARM_REPO_WORK` key in the swarm-env ConfigMap.
2. A repo's `mode` in the maintainer's `repos.yaml`. The modes named in the tracking task are `observe`, `merge`, and `merge-and-run`. Confirm with the maintainer which mode stops work on a repo.
3. Remove the repo from the allowlists.

## Audit and digest

The swarm and the maintainer keep an audit log and a digest. Their locations must be confirmed by the maintainer before this runbook is published. No paths are listed here.

## When a swarm pull request fails or is closed

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land. Re-plan the task with `make swarm-plan` rather than patching it by force.
- The maintainer marks a task that keeps failing with `[needs-owner]`. This means a human must take the task on.
