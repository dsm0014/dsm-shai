# Swarm operations runbook

One-page runbook for operating the swarm and the maintainer.

## 1. See status
1. Run `make swarm-status` to see what the swarm is doing. It also prints where the audit log and digest are.
2. Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task
1. Run `make swarm-plan` to plan one task.
2. Run `make swarm-run` to run it.

## 3. Stop
- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- Emergency stop: run `make hermes-pause REASON="<why>"`. Run `make hermes-resume` to lift it.

## 4. Kill switches
- **(a)** Stop all repo work: set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.
- **(b)** Stop maintaining one repo: set that repo's mode in the maintainer's `repos.yaml` so it no longer maintains that repo.
- **(c)** Stop all swarm access to one repo: remove it from the allowlists.

## 5. Audit and digest
- The audit log and digest locations are printed by `make swarm-status`. Use the paths it prints. This runbook does not list fixed paths.

## 6. Failed or closed swarm pull requests
- A failed or closed swarm pull request is not an error to fix by force.
- Swarm branches are never force-pushed.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human owner decides what happens next.
