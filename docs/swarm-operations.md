# Swarm operations runbook

One-page reference for operating the swarm and the maintainer. Run commands from the repository root.

## 1. Status

- `make swarm-status`: what the swarm is doing now.
- `make maint-status`: what the maintainer is doing now.

## 2. Run or plan one task

- `make swarm-plan`: plan a task without running it.
- `make swarm-run`: run a task.

## 3. Stop

| Action | Command | Effect |
|---|---|---|
| Stop the swarm | `make swarm-stop` | Stops swarm work. |
| Suspend the maintainer | `make maint-suspend` | Pauses maintainer activity. |
| Emergency stop | `make hermes-pause REASON=<reason>` | Halts work and records the reason. |
| Lift emergency stop | `make hermes-resume` | Clears the emergency stop. |
| Resume the maintainer | `make maint-resume` | Resumes maintainer activity. |

## 4. Kill switches

- **Global:** set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap. This switch applies to all repositories, not one.
- **Per repo:** set that repo's `mode` in the maintainer's `repos.yaml` to a value that stops work. Valid mode values are defined by the maintainer; check its documentation before editing.
- **Allowlists:** remove the repo from the allowlists.

## 5. Audit and digest

The maintainer keeps the audit log and the digest. This runbook does not record their paths. See the maintainer documentation for their location.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed. Its history is kept as is.
- If a task repeatedly fails, the maintainer marks it `[needs-owner]`. A task with this marker needs a human owner before the swarm retries it.
