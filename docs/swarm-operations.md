# Swarm operations runbook

## 1. Check status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing. The audit and digest status is reported in this output.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task without executing it.
- Run `make swarm-run` to run a task.

## 3. Stop

- Run `make swarm-stop` to stop the swarm.
- Run `make maint-suspend` to suspend the maintainer, and `make maint-resume` to resume it.
- For an emergency stop, run `make hermes-pause REASON="<reason>"`. A reason is required. Run `make hermes-resume` to lift the pause.

## 4. Kill switches

Use any one of these to stop swarm work on a repository. Each one takes effect without changing code.

- (a) Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap. This turns off swarm work on all repositories.
- (b) Set a repo's mode in the maintainer's `repos.yaml`. The valid modes are `observe`, `merge`, and `merge-and-run`.
- (c) Remove the repo from the allowlists.

## 5. Audit and digest

The audit log and the digest locations are not documented here. They are reported by the maintainer status output (`make maint-status`). Check that output for their current locations.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is never force-pushed. A failed or closed swarm pull request means the swarm's attempt did not land. Leave the branch as it is and do not overwrite it.

When a task keeps failing, the maintainer marks it `[needs-owner]`. This means a human must take over the task. The swarm will not retry it.
