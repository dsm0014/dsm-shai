# Swarm operations runbook

Use this page to check, run, stop, and audit the swarm and the maintainer. Work through the sections in order when you are unsure of the current state.

## 1. Status

See what the swarm and the maintainer are doing before you change anything.

- `make swarm-status` shows the swarm's workers and the task each one is running.
- `make maint-status` shows whether the maintainer is running, suspended, or paused.

Run both commands first. Do not start or stop anything until you know the current state.

## 2. Run or plan one task

- `make swarm-plan` plans a task without running it. Use it to check what would happen.
- `make swarm-run` runs one task. Run one task at a time, then check `make swarm-status`.

Plan a task before you run it, especially if it touches a repository for the first time.

## 3. Stop

- `make swarm-stop` stops the swarm.
- `make maint-suspend` suspends the maintainer. `make maint-resume` resumes it.
- Emergency stop: `make hermes-pause REASON=<why>`. `REASON` is required and must state why the pause was needed, for example `REASON="runaway pushes to one repo"`.
- `make hermes-resume` lifts the pause. Confirm the cause in `REASON` is resolved before you run it.

After any stop command, run the matching status command to confirm the change took effect.

## 4. Kill switches

Each switch turns off repo work. Each one stops work without deleting anything. Use the first one that fits.

a. Set `SWARM_REPO_WORK` in the `swarm-env` ConfigMap to turn off repo work for the swarm. Read the current value before you change it.

b. Set a repo's mode in the maintainer's `repos.yaml` to the value that disables maintenance for that repo. Check the file for the exact value it uses.

c. Remove the repo from the allowlists:
   - `SWARM_ALLOWED_REPOS` in the swarm's ConfigMap.
   - `MAINT_ALLOWED_REPOS` in the maintainer's ConfigMap.

Confirm the exact ConfigMap names in your cluster before you edit them.

## 5. Audit and digest

- Audit log: `<audit log path>` (confirm path)
- Digest: `<digest path>` (confirm path)

Check the audit log first when you need to know what the swarm did. Read the digest for a summary of recent runs.

## 6. Failed or closed swarm pull requests

- A failed or closed swarm PR is never force-pushed. Do not rewrite its branch.
- If a task keeps failing, the maintainer marks it `[needs-owner]`.
- A human owner then takes over the task.

If you see `[needs-owner]` on a task, leave the branch as it is and assign a human owner.
