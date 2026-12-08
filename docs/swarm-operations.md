# Swarm operations runbook

## 1. Check status

- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan`: plans a task.
- `make swarm-run`: runs one task.

## 3. Stop

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- `make maint-resume`: lifts the maintainer suspension.
- `make hermes-pause REASON="..."`: emergency stop. `REASON` is required.
- `make hermes-resume`: lifts the emergency stop.

## 4. Kill switches

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap to stop swarm work on repositories. TODO: confirm the disabling value against the `swarm-env` ConfigMap before relying on it.
- Set a repository's mode in the maintainer's `repos.yaml` to the mode that disables maintenance. TODO: confirm the exact mode value against `repos.yaml`.
- Remove a repository from the allowlists.

## 5. Audit and digest

- Audit log location: TODO: confirm audit location.
- Digest location: TODO: confirm digest location.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request means the task did not land.
- Swarm branches are never force-pushed.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`, which hands it to a human.
