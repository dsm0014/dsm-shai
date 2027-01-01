# Spec 24 — Front Door and Shared Memory

**Status:** IN PROGRESS (part 1 runs on the host; the phone check is open. Part 2 is in a separate pull request)

## Purpose
Phase 2 of the redesign approved on 2027-01-01. The owner drives Claude Code from the Claude app, and Hermes keeps doing background and private work on the local model. Both use one OpenViking memory, except private work.

## Behavior

### Part 1: Remote Control as a service
- `scripts/systemd/claude-remote-control@.service` is a systemd user template unit, one instance per repository (`claude-remote-control@dsm-shai`). It runs `claude remote-control` and restarts on every exit, without a rate limit.
- Every session gets its own git worktree (`--spawn worktree --no-create-session-in-dir`). None starts in the main checkout, because systemd timers run scripts from there. A session can still be told to edit files elsewhere; the permission prompt is the guard for that.
- Permission prompts stay on (`--permission-mode default`). No flag that bypasses them is used.
- It uses the owner's Claude plan login. The unit removes API key, token, endpoint and provider variables from its environment.
- `scripts/remote-control-status.sh [repo]` prints one JSON line (`healthy`, `running`, `logged_in`, `login_expires_at`, `last_restart`, `error` and others) and exits 0 only when the service is serving on the plan login. The phase 5 watchdog reads it.

### Part 2: shared memory
In a separate pull request.

## Acceptance Criteria
- [x] The service runs for dsm-shai on the plan login (`pro`), with no API key variable in the process (checked by variable name).
- [x] Linger is on, so it starts without an open terminal.
- [x] It comes back after its own process is killed. Measured 2027-01-01: `kill -9` at 14:59:43, serving again at 15:02:38. The first two restarts were refused because claude.ai still held the folder for the killed process. A clean `systemctl --user restart` served again in 5 seconds.
- [x] The status script tells "process up" apart from "serving" (offline tests in `scripts/tests/`).
- [ ] It comes back after a WSL restart (not run: the host is shared).
- [ ] The owner opens a session from the phone, and it lands in its own worktree.
