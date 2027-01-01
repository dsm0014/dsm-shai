# Spec 26 — Hermes 1.x Beside the Live One

**Status:** IN PROGRESS (running since 2027-01-01, with private and delegated work apart; open: the owner's Telegram bot and the one-week gate)

## Purpose

Phase 4 of the redesign approved on 2027-01-01. Run Hermes 1.1.3 beside the live one, so that Claude Code can hand it tasks and the owner can talk to it privately from Telegram, while Hermes 0.23.1 keeps working unchanged. Depends on specs 04, 09, 10 and 11. Details and how-to: `deploy/hermes-next/README.md`.

## Behavior

### Private and delegated work are apart
- Two instances of the same image. `hermes-next` is the owner's private chat: it has the copied sessions, Telegram and a private memory. `hermes-tasks` serves the tasks of Claude Code, whose results go to Anthropic: an empty volume, no memory, no Telegram.
- They have separate volumes, Secrets, service accounts, network rules and processes. A delegated task has a shell, so a boundary inside one pod would not hold.
- The private memory is the OpenViking account `hermes-private` (spec 24). `hermes-tasks` cannot reach OpenViking at all, because the key of the shared account is an admin key and shows the keys of that account. Claude Code puts what it knows into the task.
- `deploy/hermes-next/tests/test_split.py` fails on a manifest that mixes them. `scripts/hermes-privacy-check.sh` plants a made-up fact in the private chat and looks for it from the other side.
- Telegram stays off until that script has passed on the cluster. `scripts/setup-telegram.sh` reads the ticked box below and refuses to set up the private chat without it, so keep its wording.

### Deployment
- `hermes-next` runs in namespace `hermes`, because its one-time copy mounts the live volume (read-only) and a volume cannot cross namespaces. `hermes-tasks` copies nothing. Each has its own LiteLLM key (`chat` only).
- The copy runs once, while the live pod runs: SQLite online backup, integrity check, then a marker. In the copy every scheduled job is paused, open board tasks are blocked and work in flight is dropped.
- The model address is one setting, `HERMES_MODEL_BASE_URL`.
- Tighter than the live pod: no Kubernetes token, no GitHub, Claude or Discord credential, read-only root filesystem, no capabilities, no inbound traffic. One init container runs as root, only to make the new volume's folder belong to Hermes; without that the `hermes` command refuses to run. Outbound only to DNS, LiteLLM, OpenViking (`hermes-next` only) and a Squid listener for these two (3130) that allows GitHub and `api.telegram.org`.

### Delegation
- The API of `hermes-tasks` listens on the pod's loopback only. That of `hermes-next` has a random key that nobody knows. The skill `ask-hermes` opens a `kubectl port-forward` per call, so nothing listens in between and only the holder of the host's kubeconfig can use it. An ingress route was rejected: Tailscale can publish what the gateway serves.
- Paths (1.1.3): `POST /v1/runs` with `Idempotency-Key`, `GET /v1/runs/{id}`, `POST /v1/runs/{id}/stop`, `POST /v1/runs/{id}/approval` with `choice`, `request_id` and `execution_generation`.
- The skill can refuse a risky command but not approve one. Results are fenced as data. It does not start tasks while Hermes is paused, because Hermes's own pause does not stop API runs.

### Telegram
- Off until the owner runs `scripts/setup-telegram.sh`, which sets up the alerts of spec 23 in the same pull request, and merges that; then on by itself. One user id. Everyone else gets no reply.
- Risky commands need a typed yes (`approvals.mode: manual`; the 1.x default lets a model approve). No answer in 300 s is a no.
- One bot can also carry the alerts of spec 23, as long as hermes-next is the only reader.

### Emergency commands: the contract
The pod can only name one of six words. `scripts/hermes-control-runner.py` on the host validates it and runs `scripts/control/<word>.sh`.

| Command | Word | Script it calls | Supplied by |
|---|---|---|---|
| `/status` | `status` | `scripts/control/status.sh` | this spec |
| `/undo` | `undo` | `scripts/control/undo.sh`: opens a revert pull request, never merges | this spec |
| `/gpu off`, `/gpu on` | `gpu-off`, `gpu-on` | `scripts/gpu.sh off`, `scripts/gpu.sh on` | spec 25 |
| `/fix` | `fix` | `scripts/heal.sh --now` | spec 27 |
| `/pause` | `pause` | `scripts/pause-all.sh` | spec 27 |

- A script gets no other arguments and no stdin. Its stdout (first 3000 characters) is the reply. Exit 0 is done, 3 is "not available yet", anything else is a failure.
- After 20 s the owner is told that it still runs, and the result follows through `scripts/notify.sh`. After 15 minutes it is killed. One action runs at a time. Each word has a rate limit. Every request is logged in `~/.local/state/dsm-shai/control.jsonl`.
- Until `heal.sh`, `pause-all.sh` and `gpu.sh` exist, the commands answer "not available yet" and change nothing. Adding the file turns the command on.
- `pause-all.sh` must run `hermes pause` in both instances, and stop the running API tasks of hermes-tasks, because `hermes pause` does not.

### What 1.x changed that matters here
Read: every release note from 0.23.2 to 1.1.3. Turned off in `config.yaml`: plugin auto-update and default plugin installs, suggested jobs, prompt suggestions and titles (extra model calls), prepared compression, model-approved commands. Limited: turns (80) and goals (20), which 1.x leaves open or raises to 250. Cron's `--interpreter` is now a path to a Python.

### Patches
- **API question survives compaction:** still needed. The unpatched 1.1.3 image returns the previous question as the one in progress (`UNPATCHED=1 check_patch.py`).
- **Emergency commands while paused:** new. 1.1.3 lets only built-in commands through a pause.

## Acceptance Criteria

Rehearsed in Docker on 2027-01-01 with the real image, a copy of the live data, and a fake model and Telegram server:
- [x] The copy is consistent while the source is being written (138 sessions, 1157 messages), all jobs paused; a second start copies nothing.
- [x] Healthy within 25 s, 335 to 440 MiB in use.
- [x] A task can be started, repeated without a second run, followed, stopped and fetched through the skill; a fifth one at a time is refused with a clear message; a model failure is reported as failed.
- [x] A risky command does not run after a refusal, nor after 5 minutes without an answer.
- [x] Telegram: the owner is answered, a stranger gets nothing, and the six commands answer without a model call, also while a task runs and while Hermes is paused.
- [x] The Squid listener allows GitHub and Telegram and refuses other hosts, ports and private addresses.

- [x] The split, with made-up data: the private agent finds a planted fact by session search, grep and SQLite; the task agent finds nothing in the same three ways. The check fails when it is pointed at a pod that has the fact.

On the cluster, 2027-01-01, before the split:
- [x] `hermes-next` is healthy (460 MiB) and its copy holds 138 sessions and 1157 messages.
- [x] A delegated task used the shell on the real model and its result was fetched.
- [x] The live Hermes kept running through the Squid restart and still reaches GitHub, Discord and Anthropic only. All three jobs are paused, no extra pull request appeared, and hermes-next wrote nothing to the shared memory.
- [x] `/status` answers through the host runner. `/fix`, `/pause` and `/gpu off` say "not available yet".
- [x] Refused from the pod: other web hosts, Squid's other listeners, direct internet, the Kubernetes API, Ollama, ops, Grafana and the live Hermes API.

On the cluster, after the split:
- [x] `scripts/hermes-privacy-check.sh` ends with `Separated.`
- [x] A delegated task finishes in `hermes-tasks`: the real model looked for the planted fact by session search, grep and in the databases, and reported nothing found.
- [x] Private memory works: a made-up fact saved in `hermes-next` was recalled in a new session, and the shared account does not find it. Saving takes about a minute to become searchable.
- [x] Refused from `hermes-tasks`: OpenViking, the relay of spec 24, the API of `hermes-next` and of the live Hermes, and everything in the list above.
- [ ] `/undo` opens a revert pull request (tested with a fake `gh` only).
- [ ] Telegram with the owner's bot.
- [ ] Gate: seven days in a row with a delegated task that finished and was fetched (`scripts/hermes-next-gate.sh`).
