# Swarm operations runbook

Use this runbook to see what the swarm and the maintainer are doing, run or plan one task, stop work, and review results.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- For an emergency stop, run `make hermes-pause REASON="<why>"`. `REASON` is required.
- To lift the emergency stop, run `make hermes-resume`.
- To resume the maintainer, run `make maint-resume`.

## 4. Kill switches

Use these in order of reach, from widest to narrowest:

1. **Stop swarm work on repos:** set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap. The maintainer confirms the value that disables swarm work.
2. **Stop maintainer action on one repo:** set that repo's mode in `repos.yaml` to `observe`. The maintainer confirms that `observe` takes no action.
3. **Stop all work on one repo:** remove the repo from the allowlists.

## 5. Audit and digest

Review the audit log and the digest to see what the swarm and the maintainer did. The maintainer confirms the exact location of each.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is a normal outcome. Swarm branches are never force-pushed.

When a task keeps failing, the maintainer marks it `[needs-owner]`. A human must decide the next steps.
