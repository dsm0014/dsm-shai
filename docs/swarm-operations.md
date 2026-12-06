# Swarm operations runbook

## 1. Status
1. Check the swarm: `make swarm-status`
2. Check the maintainer: `make maint-status`

## 2. Run or plan one task
1. Plan: `make swarm-plan`
2. Run: `make swarm-run`

## 3. Stop
1. Stop the swarm: `make swarm-stop`
2. Suspend the maintainer: `make maint-suspend`
3. Emergency stop: `make hermes-pause REASON="<reason>"`
4. Lift the emergency stop: `make hermes-resume`
5. Resume the maintainer: `make maint-resume`

## 4. Kill switches
1. Disable repo work in the swarm: set `SWARM_REPO_WORK` to `<disabled-value>` in the `swarm-env` ConfigMap.
2. Stop one repo: set its mode in the maintainer's `repos.yaml` to `<disabling-mode>`.
3. Exclude a repo: remove it from the allowlists.

## 5. Audit and digest
- Audit log: `<audit-log-path>`
- Digest: `<digest-path>`

## 6. Failed or closed swarm pull requests
- Swarm pull requests are never force-pushed.
- A closed or failed pull request means the work did not land and needs review.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`.
