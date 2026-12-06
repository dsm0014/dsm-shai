# Swarm Operations Runbook

## Overview
The **swarm workers** execute automated tasks across repositories, while the **maintainer** orchestrates workflows, manages configurations, and handles edge cases. Together, they ensure consistent, auditable operations across the system.

---

## See What Is Happening
- Run `make swarm-status` to inspect the current state of the swarm workers.
- Run `make maint-status` to check the maintainer’s status and active tasks.

---

## Run or Plan One Task
- **Plan a task** (dry run): `make swarm-plan`
- **Execute a task**: `make swarm-run`

---

## Stop Operations
- **Stop the swarm**: `make swarm-stop`
- **Suspend the maintainer**: `make maint-suspend`
- **Resume the maintainer**: `make maint-resume`

For emergencies, pause operations with:
```sh
make hermes-pause REASON="<why>"
```
Lift the pause with:
```sh
make hermes-resume
```

---

## Kill Switches
1. Disable swarm operations for a repo by setting `SWARM_REPO_WORK=off` in the `swarm-env` ConfigMap.
2. Set a repo’s mode to `off` or `disabled` in the maintainer’s `repos.yaml`.
3. Remove the repo from the allowlists to block all swarm activity.

---

## Audit and Digest
The **audit log** and **digest** record all swarm and maintainer actions. These are immutable records of operations and can be inspected for compliance or debugging.

---

## Failed or Closed Pull Requests
Swarm branches are **never force-pushed**. If a pull request fails or is closed:
- It remains unchanged in the repository.
- If a task repeatedly fails, the maintainer marks it with `[needs-owner]`.
- A human owner must then decide the next steps (e.g., retry, abandon, or modify the task).
