# Swarm operations runbook

One-page reference for the swarm and the maintainer. Use plain commands and check the result of each step.

## 1. Check status

- See what the swarm is doing: `make swarm-status`
- See what the maintainer is doing: `make maint-status`

## 2. Run or plan one task

1. Plan a task: `make swarm-plan`
2. Review the plan, then run it: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Emergency stop: `make hermes-pause REASON=<short reason>`. Replace `<short reason>` with a short text reason.
- Lift the emergency stop: `make hermes-resume`
- Resume the maintainer after a suspend: `make maint-resume`

## 4. Kill switches

Use these in this order. Stop at the first one that stops the work.

1. Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
2. Set a repo's mode to `off` in the maintainer's `repos.yaml`.
3. Remove the repo from the allowlists.

## 5. Audit and digest

- Audit log: TODO: confirm path
- Digest: TODO: confirm path

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed over.
- The maintainer marks a task that keeps failing with the label `[needs-owner]`.
