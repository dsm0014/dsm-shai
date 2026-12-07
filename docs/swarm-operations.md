## Status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## Run or plan one task

- `make swarm-plan` plans one task.
- `make swarm-run` runs one task.

## Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON=<reason>` is the emergency stop. Replace `<reason>` with the reason for the stop.
- `make hermes-resume` lifts the emergency stop.
- `make maint-resume` resumes the maintainer.

## Kill switches

- Set `SWARM_REPO_WORK` in the swarm-env ConfigMap to its disabling value to turn off swarm work on repos.
- Set a repo's mode in the maintainer's `repos.yaml` to stop that repo.
- Remove a repo from the allowlists to stop the swarm from touching it.

## Audit and digest

- The maintainer writes the audit log and the digest.
- Their locations are set in the maintainer configuration.

## Failed or closed swarm pull requests

- A failed or closed swarm pull request means the swarm's attempt was rejected or did not finish.
- Swarm branches are never force-pushed, so a failed attempt is left in place.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`. A person must decide what happens next.
