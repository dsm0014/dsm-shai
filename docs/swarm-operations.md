# Swarm operations runbook

Use this page during an incident. Run commands from the repository root.

## 1. Status

- See what the swarm is doing: `make swarm-status`
- See what the maintainer is doing: `make maint-status`

## 2. Run or plan one task

- Plan a single task: `make swarm-plan`
- Run a single task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Resume the maintainer: `make maint-resume`
- Emergency stop, which pauses everything: `make hermes-pause REASON=...`. `REASON` is required. Write a short reason for the pause.
- Lift the emergency pause: `make hermes-resume`

## 4. Kill switches

Use these when a stop command is not enough. Each one stops work at a narrower level.

- (a) Stop all swarm repo work: set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- (b) Stop work on one repo: set that repo's mode in the maintainer's `repos.yaml` to its disabled value.
- (c) Stop all work on one repo: remove the repo from the allowlists.

## 5. Audit and digest

- The audit log is written to the swarm's audit output location.
- The digest is written to the swarm's digest output location.
- Check those locations for the exact paths in this environment. Do not guess them.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is not an error to fix by force.
- Swarm branches are never force-pushed.
- When a task keeps failing, the maintainer marks it `[needs-owner]`.
- A human owner decides what happens next for any `[needs-owner]` task.
