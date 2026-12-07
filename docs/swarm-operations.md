<!-- writes docs/swarm-operations.md -->
# Swarm operations runbook

One-page guide for operating the swarm and its maintainer. Run commands from the repository root. Targets are as listed here; `TODO: verify targets against the Makefile` until someone has checked them there.

## 1. Observe

Check state before you change anything.

- `make swarm-status`: shows what the swarm is doing.
- `make maint-status`: shows what the maintainer is doing.

## 2. Run or plan one task

Plan a task first, then run it.

- `make swarm-plan`: plans one task.
- `make swarm-run`: runs the planned task.

## 3. Stop

Use the least disruptive stop that fits.

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- `make hermes-pause REASON="..."`: emergency stop. `REASON` is required and must say why the stop was made.
- `make hermes-resume`: lifts the emergency stop.
- `make maint-resume`: resumes the maintainer.

## 4. Kill switches

Listed from broadest to narrowest reach. Choose the narrowest one that does the job.

1. Set `SWARM_REPO_WORK` to `off` in the swarm-env ConfigMap. This stops repo work. ConfigMap location: `TODO: confirm ConfigMap path`.
2. Set a repo's mode to its disabled mode in the maintainer's `repos.yaml`. This disables that one repo. Disabled mode name and file location: `TODO: confirm disabled mode name and repos.yaml path`.
3. Remove the repo from the allowlists. This blocks it entirely. Allowlist file names and locations: `TODO: confirm allowlist file names and locations`.

## 5. Audit and digest

- Audit log: `TODO: confirm audit path`.
- Digest: `TODO: confirm digest path`.

Do not guess these paths. If a path is still a placeholder, report it as missing rather than inventing one.

## 6. Failed or closed swarm pull requests

- Swarm pull requests are never force-pushed.
- A closed or failed pull request means the task did not land. Do not force-push over it, and do not reopen it by rewriting its history.
- The maintainer marks a task that repeatedly fails with `[needs-owner]`. A human must take that task over. Automation should not retry it.
