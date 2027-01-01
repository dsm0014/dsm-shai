# Spec 26 — Hermes 1.x Beside the Live One

**Status:** IN PROGRESS (built and rehearsed in Docker 2027-01-01; not deployed yet)

## Purpose

Phase 4 of the redesign approved on 2027-01-01. Run Hermes 1.1.3 as a second deployment on a copy of the data, so that Claude Code can hand it tasks and the owner can reach it from Telegram, while Hermes 0.23.1 keeps working unchanged. Depends on specs 04, 09, 10 and 11. Details and how-to: `deploy/hermes-next/README.md`.

## Behavior

### Deployment
- `hermes-next` runs in namespace `hermes`, because its one-time copy mounts the live volume (read-only) and a volume cannot cross namespaces. It has its own volume, service account, LiteLLM key (`chat` only) and API key.
- The copy runs once, while the live pod runs: SQLite online backup, integrity check, then a marker. In the copy every scheduled job is paused, open board tasks are blocked and work in flight is dropped.
- The model address is one setting, `HERMES_MODEL_BASE_URL`.
- Tighter than the live pod: no Kubernetes token, no GitHub, Claude or Discord credential, read-only root filesystem, no capabilities, no inbound traffic. Outbound only to DNS, LiteLLM, OpenViking and a Squid listener of its own (3130) that allows GitHub and `api.telegram.org`.

### Delegation
- The API listens on the pod's loopback only. The skill `ask-hermes` opens a `kubectl port-forward` per call, so nothing listens in between and only the holder of the host's kubeconfig can use it. An ingress route was rejected: Tailscale can publish what the gateway serves.
- Paths (1.1.3): `POST /v1/runs` with `Idempotency-Key`, `GET /v1/runs/{id}`, `POST /v1/runs/{id}/stop`, `POST /v1/runs/{id}/approval` with `choice`, `request_id` and `execution_generation`.
- The skill can refuse a risky command but not approve one. Results are fenced as data. It does not start tasks while Hermes is paused, because Hermes's own pause does not stop API runs.

### Telegram
- Off until the owner adds the Secret `hermes-telegram`; then on by itself. One user id. Everyone else gets no reply.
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
- `pause-all.sh` must also stop running API tasks of hermes-next, because `hermes pause` does not.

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

On the cluster, after the merge:
- [ ] The pod is healthy and the copied sessions are readable.
- [ ] A delegated task finishes on the real model and its result is fetched.
- [ ] The live Hermes, its volume and its CronJobs are unaffected, and no job runs twice.
- [ ] `/status` answers through the host runner.
- [ ] `/undo` opens a revert pull request (tested with a fake `gh` only).
- [ ] Telegram with the owner's bot.
- [ ] Gate: seven days in a row with a delegated task that finished and was fetched (`scripts/hermes-next-gate.sh`).
