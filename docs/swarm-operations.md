# Swarm operations runbook

Keep this page short. Each step lists the command and what it does. Items marked `TODO(owner)` must be confirmed against the repository before this runbook is relied on.

## 1. Check status

- `make swarm-status`: shows the state of the swarm.
- `make maint-status`: shows the state of the maintainer.

## 2. Run or plan one task

- `make swarm-plan`: plans a task without running it.
- `make swarm-run`: runs a task.

## 3. Stop

- `make swarm-stop`: stops the swarm.
- `make maint-suspend`: suspends the maintainer.
- `make hermes-pause REASON=<reason>`: emergency stop. Give a reason.
- `make hermes-resume`: lifts the emergency stop.
- `make maint-resume`: resumes the maintainer.

## 4. Kill switches

- Repo work in the swarm: set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to disable it. TODO(owner): confirm the value that disables it.
- One repo: set that repo's mode in the maintainer's `repos.yaml` to stop work on it. TODO(owner): confirm the valid mode values and their meaning.
- Whole repo: remove the repo from the allowlists to stop it entirely. TODO(owner): confirm the allowlist file paths.

## 5. Audit and digest

- Audit log location: TODO(owner): confirm path.
- Digest location: TODO(owner): confirm path.

## 6. Failed or closed swarm pull requests

- A swarm pull request is never force-pushed.
- A failed or closed swarm pull request means the task did not land.
- The maintainer marks a task that repeatedly fails as `[needs-owner]`. A human must take that task over.
