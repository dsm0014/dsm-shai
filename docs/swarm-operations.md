# Swarm operations runbook

## 1. Observe

- Run `make swarm-status` to see what the swarm is doing. Its output also shows where the audit log and digest are kept.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task.
- Run `make swarm-run` to run it.

## 3. Stop

- Run `make swarm-stop` to stop the swarm.
- Run `make maint-suspend` to suspend the maintainer.
- For an emergency stop, run `make hermes-pause REASON=<reason>`, where `<reason>` is a short text reason you supply.
- Run `make hermes-resume` to lift that pause.
- Run `make maint-resume` to resume the maintainer.

## 4. Kill switches

1. Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to `<disabling value>`.
2. Set a repo's `mode` in the maintainer's `repos.yaml` to `<disabled mode>`.
3. Remove the repo from the allowlists.

## 5. Audit and digest

The audit log and digest paths are not written in this runbook. Find them in the output of `make swarm-status`.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is never force-pushed. If a task keeps failing, the maintainer marks it `[needs-owner]`. The owner then decides what to do next.
