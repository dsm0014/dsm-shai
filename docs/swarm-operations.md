# Swarm operations

This runbook lives in `docs/swarm-operations.md`. It covers how a maintainer checks, runs, stops, and controls the swarm and the maintainer.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans one task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON=<reason>` is the emergency stop. Always give a reason.
- `make hermes-resume` lifts the emergency stop.
- `make maint-resume` resumes the maintainer.

## 4. Kill switches

- To stop repo work, set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- To stop maintenance on one repo, change that repo's mode in the maintainer's `repos.yaml`.
- To exclude a repo, remove it from the allowlists.

## 5. Audit and digest

The audit and the digest are where operators look for a record of swarm activity.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is never force-pushed over. If a task repeatedly fails, the maintainer marks it `[needs-owner]`, which means a human must take it over.
