# Swarm operations runbook

Use this page to observe, run, stop, and restrict the swarm.

## 1. Observe

- Check the swarm: `make swarm-status`
- Check the maintainer: `make maint-status`

## 2. Run or plan one task

1. Plan the task: `make swarm-plan`
2. Run the task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Resume the maintainer: `make maint-resume`
- Emergency stop (REASON is required):

  ```
  make hermes-pause REASON=<reason>
  ```

- Lift the emergency stop: `make hermes-resume`

## 4. Kill switches

Use these in order of reach. Stop at the first switch that halts the work you need to halt.

1. Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap. Before you change it, confirm the accepted value in that ConfigMap.
2. Set a repo's mode in the maintainer's `repos.yaml`.
3. Remove the repo from the allowlists.

## 5. Audit and digest

- The audit log and the digest are written by the swarm. This runbook does not record their locations. Confirm the paths with the maintainer before you rely on them.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`. Treat that label as a request for a person to take over the task.
