# Swarm operations runbook

## 1. Check status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task.
- Run `make swarm-run` to run one task.

## 3. Stop

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- Emergency stop: `make hermes-pause REASON="..."`. Set REASON to a short description of why you are stopping.
- `make hermes-resume`: lifts the emergency stop.
- `make maint-resume`: resumes the maintainer.

## 4. Kill switches

1. Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
2. Set a repo's mode to `off` in the maintainer's `repos.yaml`.
3. Remove the repo from the allowlists.

## 5. Audit and digest

- The location of the audit log and digest is not yet documented. The maintainer must fill this in before this runbook is relied on.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land. Do not reopen it or force-push it.
- The maintainer marks a task that keeps failing with `[needs-owner]`. A human must take over that task.
