# Swarm operations runbook

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs it.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- Emergency stop: `make hermes-pause REASON="<why you are stopping>"`. `REASON` is required. `make hermes-resume` lifts the pause.

## 4. Kill switches

- Stop all repo work: set `SWARM_REPO_WORK` to `disabled` in the `swarm-env` ConfigMap. Locate that ConfigMap by searching the repository for `swarm-env`.
- Stop one repo: set that repo's `mode` to `off` or `paused` in the maintainer's `repos.yaml`.
- Stop the swarm from touching a repo: remove the repo from the allowlists.

## 5. Audit and digest

The location of the audit log and the digest is not known from the available input. Confirm both paths with the maintainer before relying on them.

## 6. Failed or closed swarm pull requests

A failed or closed swarm PR is never force-pushed over. A human reviews it. When the maintainer sees a task fail repeatedly, it marks that task `[needs-owner]`, and a human owner must take that task on.
