# Swarm operations runbook

One page. Run commands from the repository root.

## 1. Check status

- `make swarm-status`: swarm state.
- `make maint-status`: maintainer state.

## 2. Run or plan one task

- `make swarm-plan`: plan a task without running it.
- `make swarm-run`: run a task.

## 3. Stop

- `make swarm-stop`: stop the swarm.
- `make maint-suspend`: suspend the maintainer.
- Emergency stop: `REASON="<why>" make hermes-pause`. Set `REASON` to a short explanation.
- `make hermes-resume`: lift the pause.
- `make maint-resume`: resume the maintainer.

## 4. Kill switches

- Disable all swarm repo work: set `SWARM_REPO_WORK` to `disabled` in the `swarm-env` ConfigMap.
- Stop one repo: set that repo's `mode` in the maintainer's `repos.yaml` (`deploy/hermes/jobs/repo-maintainer/repos.yaml`) to the disabled value used in that file. The exact value is not confirmed in this runbook; check the existing values in the file.
- Block a repo from the allowlists: remove it from the allowlists in `deploy/hermes/kustomization.yaml` and `deploy/hermes/jobs/repo-maintainer/repos.yaml`.

## 5. Audit and digest

- Audit log location: not documented in this runbook. Check the maintainer's own documentation before relying on it.
- Digest location: not documented in this runbook. Check the maintainer's own documentation before relying on it.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed. A failed or closed swarm pull request is not rewritten in place.
- When a task keeps failing, the maintainer marks it `[needs-owner]`. Treat that label as a request for a human decision before the task runs again.
