# Swarm operations runbook

This runbook covers how to check, run, stop, and audit the swarm and the maintainer. Use only the commands listed here.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. Resume it with `make maint-resume`.
- For an emergency stop, run `make hermes-pause REASON="<why>"`. The `REASON` value is required. Lift the pause with `make hermes-resume`.

## 4. Kill switches

Use one of these to stop swarm work on a repo without using the make targets above:

- (a) Set `SWARM_REPO_WORK` to `disabled` in the `swarm-env` ConfigMap.
- (b) Set a repo's mode to `off` or `paused` in the maintainer's `repos.yaml`.
- (c) Remove the repo from the allowlists.

## 5. Audit and digest

The audit log and the digest are written to locations set by the maintainer configuration. Check the maintainer configuration for the exact paths.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is never force-pushed. If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must then decide the next step.
