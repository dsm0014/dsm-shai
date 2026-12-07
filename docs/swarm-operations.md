# Swarm operations runbook

This runbook covers how to check, run, stop, and kill swarm and maintainer work. Commands are run from the repository root. For targets, see the [Makefile](../Makefile).

## 1. Check status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a single task.
- Run `make swarm-run` to run it.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- Emergency stop: run `make hermes-pause REASON="<why>"`. A REASON is required. Lift the pause with `make hermes-resume`.

## 4. Kill switches

These stop work without running a command. Each one needs a config edit.

- Set `SWARM_REPO_WORK` to its off value in the `swarm-env` ConfigMap. TODO: confirm the off value and the ConfigMap location.
- In the maintainer's `repos.yaml`, set the repo's mode to `disabled` or the equivalent off mode. TODO: confirm the off mode name and the `repos.yaml` location.
- Remove the repo from the allowlists. TODO: confirm the allowlist file names and locations.

## 5. Audit and digest

- Audit log: TODO: confirm path.
- Digest: TODO: confirm path.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is not an error to fix by force.
- Swarm branches are never force-pushed.
- When a task keeps failing, the maintainer marks it `[needs-owner]`. A human must take over that task.
