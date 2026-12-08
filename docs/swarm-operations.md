# Swarm operations runbook

One-page guide for operators. Use only the make targets listed here.

## 1. Observe

- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan`: plans a task.
- `make swarm-run`: runs it.

## 3. Stop

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer. Resume it with `make maint-resume`.
- Emergency stop: `make hermes-pause REASON="short reason"`. Lift it with `make hermes-resume`.

## 4. Kill switches

- **Stop all swarm repo work:** in the `swarm-env` ConfigMap, set `SWARM_REPO_WORK` to `off`.
- **Stop maintenance on one repo:** set that repo's mode in the maintainer's `repos.yaml`. The modes named in the maintainer are `observe`, `merge`, and `merge-and-run`. Confirm which value stops maintenance before relying on it.
- **Cut off all swarm access to one repo:** remove the repo from the allowlists.

## 5. Audit and digest

- The audit log and the digest are where you review what the swarm did.
- This runbook does not fix their exact paths. Find them in the swarm's configuration and output before you rely on them.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is a normal outcome.
- The swarm never force-pushes, so it never rewrites history on a PR branch.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must take that task over.

[Makefile](../Makefile)
