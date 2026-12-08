# Swarm operations runbook

This page covers how to check, run, stop, and kill the swarm and the maintainer. Commands are run from the repository root.

## 1. Status

- `make swarm-status` shows what the swarm is doing.
- `make maint-status` shows what the maintainer is doing.

## 2. Run or plan one task

- `make swarm-plan` plans a task.
- `make swarm-run` runs it.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. Lift it with `make maint-resume`.
- `make hermes-pause REASON=<reason>` is the emergency stop. It requires a reason. Lift it with `make hermes-resume`.

## 4. Kill switches

- **All repo work:** set `SWARM_REPO_WORK` to off in the `swarm-env` ConfigMap. The value that disables repo work is not stated in this runbook. Confirm it in the ConfigMap's own documentation before changing it. Its location in this repository is not confirmed here.
- **One repo:** set that repo's mode in the maintainer's `repos.yaml` to stop work on it. The file's path is not confirmed here.
- **Untouchable repo:** remove the repo from the allowlists to stop the swarm from touching it. The allowlist location is not confirmed here.

## 5. Audit and digest

The location of the audit log and the digest is not confirmed in this runbook. Find them before relying on this section.

## 6. Failed or closed swarm pull requests

- A swarm pull request is never force-pushed.
- If a pull request fails or is closed, the work is not retried in place.
- The maintainer marks a task that keeps failing with the label `[needs-owner]`.
