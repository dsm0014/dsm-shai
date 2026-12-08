# Swarm operations runbook

This runbook covers day-to-day control of the swarm and the maintainer. Keep it short; use the kill switches if in doubt.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs a task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- Emergency stop: `make hermes-pause REASON=<reason>`. Lift it with `make hermes-resume`.

## 4. Kill switches

Use these to stop the swarm without a make target.

- (a) Stop repo work: set `SWARM_REPO_WORK` to off in the swarm-env ConfigMap.
- (b) Disable one repo: set that repo's mode in the maintainer's `repos.yaml` to the disabled value.
- (c) Stop the swarm touching a repo: remove the repo from the allowlists.

## 5. Audit and digest

TODO(maintainer): confirm audit and digest paths

## 6. Failed or closed swarm pull requests

Swarm pull requests are never force-pushed. A failed or closed swarm pull request means the task did not land. It needs no force-push. If a task keeps failing, the maintainer marks it `[needs-owner]`.
