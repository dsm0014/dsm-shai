# Swarm operations runbook

## 1. Status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs a task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. Resume it with `make maint-resume`.
- Emergency stop: `make hermes-pause REASON=...`. REASON is required and should be a short reason. Lift the emergency stop with `make hermes-resume`.

## 4. Kill switches

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap to stop swarm work.
- Set a repo's mode to disabled in the maintainer's `repos.yaml` to stop work on that repo.
- Remove a repo from the allowlists to stop all work on it.

## 5. Audit and digest

- Audit log: TODO: confirm path
- Digest: TODO: confirm path

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is not an error to fix by force.
- Swarm branches are never force-pushed.
- The maintainer marks a task that keeps failing with the label [needs-owner]. A human owner then decides what happens next.
