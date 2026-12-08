# Swarm operations runbook

Use this runbook to see what the swarm and the maintainer are doing, run or plan one task, stop work, and find the audit and digest.

## 1. Observe

- Swarm status: `make swarm-status`
- Maintainer status: `make maint-status`

## 2. Run or plan one task

- Plan a task without running it: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Resume the maintainer: `make maint-resume`
- Emergency stop: `make hermes-pause REASON=<reason>`. `REASON` is required. Give a short, specific reason.
- Lift the emergency stop: `make hermes-resume`

## 4. Kill switches

Each switch stops swarm work on a repo. Confirm the exact values and file locations with the maintainer before you change them.

- Set `SWARM_REPO_WORK` in the swarm-env ConfigMap.
- Set the repo's mode in the maintainer's `repos.yaml`.
- Remove the repo from the allowlists.

## 5. Audit and digest

- Audit log location: must be confirmed with the maintainer.
- Digest location: must be confirmed with the maintainer.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed.
- The maintainer marks a task that keeps failing with `[needs-owner]`. That task then needs a human owner.
