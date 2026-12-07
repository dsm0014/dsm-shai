# Swarm operations runbook

## 1. Status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer.
- `make hermes-pause REASON="<why>"` is the emergency stop. It requires a reason.
- `make hermes-resume` lifts the emergency stop.
- `make maint-resume` resumes the maintainer.

## 4. Kill switches

- **SWARM_REPO_WORK:** a key in the `swarm-env` ConfigMap. Set it there to turn off swarm work on repos.
- **Repo mode:** each repo has a mode in the maintainer's `repos.yaml`. Change that repo's mode there to stop the maintainer acting on it.
- **Allowlists:** remove a repo from the allowlists to stop the swarm from targeting it.

## 5. Audit and digest

- The exact path of the audit log is not confirmed in this runbook. Check with the maintainer before relying on a location.
- The exact path of the digest is not confirmed in this runbook. Check with the maintainer before relying on a location.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is never force-pushed.
- If a task keeps failing, the maintainer marks it with the label `[needs-owner]`.
