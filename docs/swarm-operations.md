# Swarm Operations Runbook

One-page runbook for checking, running, stopping, and auditing the swarm and the maintainer.

## 1. Status

See what the swarm and the maintainer are doing:

```bash
make swarm-status
make maint-status
```

## 2. Run or plan one task

Plan a task first, then run it:

```bash
make swarm-plan
make swarm-run
```

## 3. Stop

Stop the swarm:

```bash
make swarm-stop
```

Suspend or resume the maintainer:

```bash
make maint-suspend
make maint-resume
```

Emergency stop. Always pass `REASON`:

```bash
make hermes-pause REASON="<why you are stopping>"
```

Lift the emergency stop:

```bash
make hermes-resume
```

## 4. Kill switches

Use these to stop repo work without the Make targets above:

- Set `SWARM_REPO_WORK` to `off` in the `swarm-env` ConfigMap to stop repo work.
- Set a repo's mode in the maintainer's `repos.yaml` to `<mode value to confirm>` to stop work on that repo.
- Remove a repo from the allowlists (`<allowlist file to confirm>`) to stop all work on it.

## 5. Audit and digest

- Audit log: `<path to confirm>`
- Digest: `<path to confirm>`

## 6. Failed or closed swarm pull requests

- A failed or closed swarm pull request is not a reason to force-push. Swarm branches are never force-pushed.
- The maintainer marks a task that keeps failing with `[needs-owner]`. A human owner must then decide what happens next.
