# Swarm operations runbook

One-page runbook for the swarm and the maintainer. Commands are `make` targets. Where a value or location is not confirmed in the repository, this page says so and the maintainer must fill it in.

## 1. See what is happening

- [ ] `make swarm-status`: swarm state.
- [ ] `make maint-status`: maintainer state.

## 2. Run or plan one task

- [ ] `make swarm-plan`: plan a task without running it.
- [ ] `make swarm-run`: run the planned task.

## 3. Stop

- [ ] `make swarm-stop`: stop the swarm.
- [ ] `make maint-suspend`: suspend the maintainer.
- [ ] `make maint-resume`: resume the maintainer after a suspend.
- [ ] `make hermes-pause REASON="<short reason>"`: emergency stop. `REASON` is required.
- [ ] `make hermes-resume`: lift the emergency stop set by `hermes-pause`.

## 4. Kill switches

Use the narrowest switch that stops the problem.

- [ ] **(a) Stop swarm work on all repos:** set `SWARM_REPO_WORK` to the off value in the `swarm-env` ConfigMap. The ConfigMap is defined in `deploy/hermes/kustomization.yaml`. Maintainer to confirm the exact off value there; it is not verified in this runbook.
- [ ] **(b) Stop maintainer work on one repo:** set that repo's mode in the maintainer's `repos.yaml` to the disabled mode. Maintainer to confirm the exact value the repository defines.
- [ ] **(c) Stop all work on one repo:** remove the repo from the allowlists.

## 5. Audit and digest

- Audit log location: maintainer must fill in.
- Digest location: maintainer must fill in.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is not an error to fix by force.
- Swarm branches are never force-pushed.
- If a task keeps failing, the maintainer marks it `[needs-owner]`. A human must then take it over.
