# Swarm operations runbook

This runbook covers day-to-day operation of the swarm and the maintainer. Use only the commands listed here.

## 1. Check status

- Run `make swarm-status` to see what the swarm is doing.
- Run `make maint-status` to see what the maintainer is doing.

## 2. Run or plan one task

- Run `make swarm-plan` to plan a task without executing it.
- Run `make swarm-run` to run one task.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. Resume it with `make maint-resume`.
- `make hermes-pause REASON=...` is the emergency stop. `REASON` is a short, required reason. Lift it with `make hermes-resume`.

## 4. Kill switches

Use these to stop swarm work without running a make target:

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap to stop all swarm repo work.
- Set a repo's mode to disabled in the maintainer's `repos.yaml` to stop work on that repo.
- Remove a repo from the allowlists to stop all swarm access to it.

The exact disabled mode value in `repos.yaml` and the exact names of the allowlists are not stated in this runbook. Confirm them in the repository before relying on these switches.

## 5. Audit and digest

The audit log and the digest are where the record of swarm and maintainer actions is kept. Check both after any run. Their locations are not recorded in this runbook; confirm them in the repository before relying on this section.

## 6. Failed or closed swarm pull requests

A failed or closed swarm pull request is a normal outcome. Swarm pull requests are never force-pushed, so a failed attempt is left as it is. A new attempt is a new commit or a new pull request.

If the maintainer marks a task that repeatedly fails with the label `[needs-owner]`, a human must decide the next steps. Do not retry that task automatically.
