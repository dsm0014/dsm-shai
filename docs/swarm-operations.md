# Swarm operations runbook

This runbook covers how to see, run, stop, and kill swarm work and the maintainer.

## 1. See what is happening

- Run `make swarm-status` to see the swarm.
- Run `make maint-status` to see the maintainer.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task.
- Run `make swarm-run` to run one task.

## 3. Stop

- Run `make swarm-stop` to stop the swarm.
- Run `make maint-suspend` to suspend the maintainer.
- For an emergency stop of everything, run `make hermes-pause REASON="<why>"`.
- To lift the emergency stop, run `make hermes-resume`.
- To resume the maintainer, run `make maint-resume`.

## 4. Kill switches

- To stop all swarm repo work, set `SWARM_REPO_WORK` to `disabled` in the `swarm-env` ConfigMap.
- To stop one repo's work, set that repo's mode in the maintainer's `repos.yaml` to its stop value. TODO: maintainer to confirm the stop value.
- To block one repo entirely, remove it from the allowlists.

## 5. Audit and digest

- Audit log location: TODO for maintainer to fill in.
- Digest location: TODO for maintainer to fill in.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is not an error to fix by force.
- Swarm branches are never force-pushed.
- When a task keeps failing, the maintainer marks it `[needs-owner]` for a human to take over.
