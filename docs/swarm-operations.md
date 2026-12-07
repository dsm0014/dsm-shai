# Swarm operations runbook

## 1. Status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task.
- Run `make swarm-run` to run one task.

## 3. Stop

- Run `make swarm-stop` to stop the swarm.
- Run `make maint-suspend` to suspend the maintainer. Resume it with `make maint-resume`.
- For an emergency stop of everything, run `make hermes-pause REASON="short reason"`. Lift it with `make hermes-resume`.

## 4. Kill switches

- To stop all repo work, set `SWARM_REPO_WORK` to `off` in the swarm-env ConfigMap.
- To stop maintaining one repo, set that repo's `mode` in the maintainer's `repos.yaml` to the value that disables maintenance. Check the accepted values in that file first.
- To stop all swarm access to one repo, remove it from the allowlists.

## 5. Audit and digest

The swarm and the maintainer record their actions and summaries in the audit log and the digest. Check both after any stop or run.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is a normal outcome, not an emergency. Swarm branches are never force-pushed, so history is preserved. If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must then decide the next steps.
