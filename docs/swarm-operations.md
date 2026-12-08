# Swarm operations runbook

One page. Run commands from the repository root.

## 1. Check status

- `make swarm-status`: what the swarm is doing.
- `make maint-status`: what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan`: plan a task.
- `make swarm-run`: run one task.

## 3. Stop

- `make swarm-stop`: stop the swarm.
- `make maint-suspend`: suspend the maintainer.
- Emergency stop: `make hermes-pause REASON="<why>"`. `REASON` is required.
- Lift the emergency stop: `make hermes-resume`.
- Resume the maintainer: `make maint-resume`.

## 4. Kill switches

- Turn off repo work: set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap.
- Stop work on one repo: set that repo's mode in the maintainer's `repos.yaml`.
- Remove a repo from the allowlists so the swarm cannot act on it.

## 5. Audit and digest

See the maintainer status output.

## 6. Failed or closed swarm pull request

- Swarm pull requests are never force-pushed.
- A failed or closed swarm pull request means the task did not land. Review it. Do not rewrite it.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`. That task needs a human owner before it runs again.
