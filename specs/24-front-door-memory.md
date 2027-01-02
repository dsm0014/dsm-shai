# Spec 24 — Front Door and Shared Memory

**Status:** IN PROGRESS (part 1 runs on the host; the phone check is open. Part 2 is live since 2027-01-01)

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
Hermes and Claude Code use the official OpenViking plugins (Hermes 3.0.2, Claude Code 1.0.4, both from commit `69cfdc1d`) with the same OpenViking account and user, `hermes`/`hermes`. Both recall before a turn and save after it. Neither plugin updates itself.

```mermaid
flowchart LR
    cc["Claude Code on the PC<br/>(dsm-shai only)"] -- "own key" --> gate["claude-gate<br/>10.43.0.193:8080"]
    gate -- "mTLS, shared key<br/>allowlist" --> ov["OpenViking"]
    hermes["Hermes"] -- "mTLS, shared key" --> ov
```

- **Route.** Claude Code talks to a small relay in the `openviking` namespace at a fixed ClusterIP. There is no Ingress, NodePort, LoadBalancer or loopback listener. The mesh's deny-all and a NetworkPolicy both refuse pods.
- **Credential.** OpenViking allows one key per user, so the relay holds the shared key and Claude Code holds a key that works only at the relay. The relay passes an allowlist of paths and MCP tools. The MCP tool `list_users`, which would show the shared key, is refused.
- **Limits of this.** Any process of the owner's login on the PC can reach ClusterIPs and use `kubectl`. The relay narrows what the plugin's credential can do. It does not contain a session that the owner lets run `kubectl`.
- **Scope.** `.claude/settings.json` turns the plugin on for this repository. `scripts/install-claude-memory.sh` installs it. Owner's choice: `claude plugin install openviking-memory@dsm-shai --scope user`, plus the same `OPENVIKING_CLI_CONFIG_FILE` in `~/.claude/settings.json`, would save and recall in every project on the PC.
- **Automated runs** set `OPENVIKING_BYPASS_SESSION=1` (`claude-haiku.sh` does). Future repair and audit runs must too.
- **Idle sessions** are committed by the server (`session_auto_commit`, off by default upstream), so a phone session that is never closed still becomes memory.
- **When the GPU is busy,** recall returns nothing and the turn goes ahead.

### Private memory
- The private chat is `hermes-next` (spec 26): its own pod, volume and OpenViking account, `hermes-private`. What is said there stays out of the shared memory.
- A separate user is not enough. The first user of an account is its admin and can issue keys for the others, so private memory has its own account.
- **What is said to Hermes 0.23.1 is not private.** It goes into the shared memory, and Claude Code can recall it.

### Memory from before the split
Counted 2027-01-01, not moved or deleted: 230 files. `hermes/hermes` owns 218, and `dsm-shai/agent`, `verify/verify`, `litellm-mcp/gateway` and `default/default` own 3 each. Claude Code can recall the 218. The owner chose to share all of them (2027-01-01).

## Acceptance Criteria
- [x] The service runs for dsm-shai on the plan login (`pro`), with no API key variable in the process (checked by variable name).
- [x] Linger is on, so it starts without an open terminal.
- [x] It comes back after its own process is killed. Measured 2027-01-01: `kill -9` at 14:59:43, serving again at 15:02:38. The first two restarts were refused because claude.ai still held the folder for the killed process. A clean `systemctl --user restart` served again in 5 seconds.
- [x] The status script tells "process up" apart from "serving" (offline tests in `scripts/tests/`).
- [ ] It comes back after a WSL restart (not run: the host is shared).
- [ ] The owner opens a session from the phone, and it lands in its own worktree.
- [x] Claude Code to Hermes, before merge: a made-up fact told to Claude Code through the relay was recalled by Hermes (new image and config, run on the PC against the `verify` account, `chat` model). 2027-01-01.
- [x] Hermes to Claude Code, before merge: a second made-up fact told to Hermes was recalled by Claude Code. Same setup.
- [x] A project install covers sessions in the repository's git worktrees.
- [x] `hermes/hermes` and `hermes-private` cannot read each other: search, file read, tree, grep and forged identity headers found nothing, and the admin calls returned 403, in both directions. Each side found its own fact. 2027-01-01.
- [x] Live, both ways: a made-up fact told to Claude Code was recalled by Hermes, and another one the other way round. 2027-01-01.
- [x] The relay, live: a missing or wrong key gets 401, admin and tree paths get 403, and only the nine allowed MCP tools are offered. Refusing deletes and writes is covered by the offline tests only, so that no test can harm real memory.
- [x] Pods cannot call the relay: connection reset from `hermes` and `hermes-tasks`, by service and by pod address.
- [x] A fact in `hermes-private` is not found or read through the relay, also with forged identity headers.
- [x] No address for the relay outside the PC, by configuration: ClusterIP only, no Ingress or route, no listener on the host, no tailnet subnet route. Not tried from a second device.
- [x] Existing memories are intact: the same 217 memory files, hidden files not counted, before and after the rollout.
- [x] An idle session is committed by the server. 2027-01-01, after the scan rate was raised: one pass over 5,409 sessions took 2 minutes, and a made-up fact from an idle session was found.
