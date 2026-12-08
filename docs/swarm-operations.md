# Swarm operations runbook

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs the planned task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- Emergency stop: `make hermes-pause REASON="<reason>"` pauses Hermes and records the reason.
- Lift the pause with `make hermes-resume`.
- Resume the maintainer with `make maint-resume`.

## 4. Kill switches, in order of reach

1. Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap. This stops swarm work on all repos.
2. Set one repo's mode in the maintainer's `repos.yaml` to a non-running mode. Use `observe`, the lowest mode listed for the maintainer. Confirm with the maintainer if a disabled value is required.
3. Remove the repo from the allowlists. This is the widest-reaching single-repo cut-off.

## 5. Audit and digest

- Audit log: (location to be confirmed by the maintainer)
- Digest: (location to be confirmed by the maintainer)

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed over.
- Its branch is left as it is.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must take over the task.
