# Swarm operations runbook

One-page guide for operating the swarm and the maintainer.

## 1. See what is happening

- Run `make swarm-status` to see the swarm's current state.
- Run `make maint-status` to see the maintainer's current state.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task without running it.
- Run `make swarm-run` to run one task.

## 3. Stop

- Run `make swarm-stop` to stop the swarm.
- Run `make maint-suspend` to suspend the maintainer. Run `make maint-resume` to resume it.
- Emergency stop:
  1. Run `make hermes-pause REASON=...`, and replace `...` with a short reason.
  2. To lift the pause, run `make hermes-resume`.

## 4. Kill switches, in order of reach

Use the first switch that is enough. Each one reaches further than the one before it.

1. Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to stop swarm work on repos.
2. Set a repo's mode in the maintainer's `repos.yaml` to stop the maintainer acting on that repo.
3. Remove the repo from `SWARM_ALLOWED_REPOS` and `MAINT_ALLOWED_REPOS`.

## 5. Audit and digest

- The location of the audit log and the digest is to be confirmed by the maintainer.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed.
- The maintainer marks a task that keeps failing with `[needs-owner]`.
