# Swarm operations runbook

One-page runbook for operating the swarm and the maintainer. Run commands from the repository root.

## 1. Check status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.
- Check both before you plan, run, or stop anything.

## 2. Run or plan one task

1. `make swarm-plan` plans a task without running it.
2. Review the plan.
3. `make swarm-run` runs one task.

## 3. Stop

- Stop the swarm: `make swarm-stop`.
- Suspend the maintainer: `make maint-suspend`.
- Resume the maintainer: `make maint-resume`.
- Emergency stop: `make hermes-pause REASON="<why>"`. `REASON` is required.
- Lift the emergency stop: `make hermes-resume`.

## 4. Kill switches

Use the narrowest switch that works.

a. **Stop all swarm work:** set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap.

b. **Stop maintenance for one repo:** in the maintainer's `repos.yaml`, set that repo's mode to `observe`. The modes are `observe`, `merge`, and `merge-and-run`. `observe` does not act on the repo.

c. **Stop the swarm touching one repo:** remove the repo from both `SWARM_ALLOWED_REPOS` and `MAINT_ALLOWED_REPOS`. Removing it from only one list leaves the other path open.

## 5. Audit and digest

- The audit log and the digest are kept at the locations set in the maintainer configuration. Check the maintainer configuration for the current paths.
- Do not guess these paths. Read them from the maintainer configuration.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request means the swarm's attempt did not land. Nothing was merged from that attempt.
- Swarm branches are never force-pushed. Do not force-push to them to fix a failure.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must then decide the next steps.
- Do not re-run a `[needs-owner]` task until a human has decided what to do.
