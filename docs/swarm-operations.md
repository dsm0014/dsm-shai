# Swarm operations runbook

Short reference for checking, running, and stopping the swarm and the maintainer.

## 1. Status

- Swarm: `make swarm-status`
- Maintainer: `make maint-status`

## 2. Run or plan one task

- Plan a task: `make swarm-plan`
- Run a task: `make swarm-run`

## 3. Stop

- Stop the swarm: `make swarm-stop`
- Suspend the maintainer: `make maint-suspend`
- Resume the maintainer: `make maint-resume`
- Emergency stop: `make hermes-pause REASON=<reason>`. Give a reason every time.
- Lift the emergency stop: `make hermes-resume`

## 4. Kill switches

Use these to stop work on a repo without stopping the whole swarm.

- (a) Set `SWARM_REPO_WORK` in the swarm-env ConfigMap to its stop value. The stop value is not confirmed in this runbook.
- (b) Set the repo's mode in the maintainer's `repos.yaml` to its stop value. The stop value is not confirmed in this runbook; check the `repos.yaml` schema before using it.
- (c) Remove the repo from the allowlists.

## 5. Audit and digest

The audit log and the digest are where this runbook's sources place them. The location is not confirmed here, so confirm it with the maintainer before relying on either one.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed. A failed or closed one stays as it is.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. That label means a person must decide what happens next.
