# Swarm Operations Runbook

## 1. Check Status
- Run `make swarm-status` to see the current state of the swarm.
- Run `make maint-status` to see the maintainer's current activities.

## 2. Run or Plan a Task
- Plan a task with `make swarm-plan`.
- Execute a task with `make swarm-run`.

## 3. Stop Operations
- Stop the swarm with `make swarm-stop`.
- Suspend the maintainer with `make maint-suspend`.
- Resume the maintainer with `make maint-resume`.
- For an emergency stop, run `make hermes-pause REASON=<reason>` and lift it later with `make hermes-resume`.

## 4. Kill Switches
- Disable swarm repo work by setting `SWARM_REPO_WORK=off` in the `swarm-env` ConfigMap.
- Stop maintainer work on a repo by setting its mode to `observe` in the maintainer's `repos.yaml`.
- Remove a repo from the allowlists to halt all work on it.

## 5. Audit and Digest
- **Audit log**: Location not specified in task; write `location: TBD`.
- **Digest**: Location not specified in task; write `location: TBD`.

## 6. Failed or Closed Swarm Pull Requests
- Swarm pull requests are **never force-pushed**.
- A failed or closed PR means the task did not land as-is.
- If a task repeatedly fails, the maintainer marks it with `[needs-owner]` in `repos.yaml`, requiring human intervention.

---
*Rules*: Only use the provided `make` targets, variables, and files. Relative links to existing files only.
