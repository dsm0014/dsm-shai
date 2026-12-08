# Swarm operations runbook

This runbook covers how to check, run, stop, and control the swarm and the maintainer.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make maint-resume` resumes the maintainer.

Emergency stop:

- `make hermes-pause REASON="<why>"` pauses everything. A REASON is required.
- `make hermes-resume` lifts that pause.

## 4. Kill switches

- (a) Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to stop swarm work on repositories.
- (b) Set a repo's mode in the maintainer's `repos.yaml` to disable that repo.
- (c) Remove a repo from the allowlists to block it entirely.

## 5. Audit and digest

The audit log and the digest are produced by the maintainer. To find their location, check the output of `make maint-status`.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is normal and is not a reason to alarm. Swarm branches are never force-pushed. The maintainer marks a task that repeatedly fails with the `[needs-owner]` label. This label means a human must decide the next step.
