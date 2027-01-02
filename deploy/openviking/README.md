# deploy/openviking

OpenViking context service (spec 03). Namespace `openviking`. ClusterIP `openviking.openviking.svc:1933`.

## Image

`ghcr.io/volcengine/openviking:v0.5.5@sha256:d0d6d5c2dad366b81d970caf420ce186723e539ffc781b80620298675ea5accc`

The upstream project publishes this image, so the repo does not build one (spec 03 says to pin an official image and skip the build). Bump by changing the tag and the digest together, then checking `/health`, `/ready` and the verification steps below.

## Config

`ov.conf` (ConfigMap `openviking-config`, mounted at `/etc/openviking`, selected with `OPENVIKING_CONFIG_FILE`):

- `embedding.dense`: provider `openai` at `http://embed.llamacpp.svc:8080/v1`, model `embed`, dimension 768. Keep these three: OpenViking records them with the stored vectors. `embedding.max_input_tokens` is 1024, so that a long text is cut before the model's own limit (`deploy/llamacpp/README.md`).
- `vlm`, the model that turns sessions into memories: the same endpoint, alias `chat` since 2026-11-25, `max_retries: 10`, one at a time. The reasons are under "Memory extraction" below.
- `server.root_api_key` and the LiteLLM key come from `${...}` placeholders, filled from the SOPS Secret `openviking-secrets`.

No cloud provider appears anywhere in the config. Since 2027-01-01 it calls llama.cpp directly; what this file says about LiteLLM's keys and limits below is from before.

## Secrets (SOPS, `deploy/secrets/openviking.sops.yaml`)

| Key | Use |
|---|---|
| `litellm-key` | The old LiteLLM key; llama.cpp ignores it. In LiteLLM: virtual key `openviking`, allowlist must include `embed` (embeddings) and `chat` (memory extraction, `ov.conf` `vlm.model`), budget 20, 120 rpm |
| `root-api-key` | OpenViking root key. Required because the server binds `0.0.0.0`. Root keys cannot reach tenant data APIs in `api_key` mode. |
| `verify-user-key` | User key of the verification account `verify` (verification only; revoke when no longer needed) |

Rotate a LiteLLM key with `/key/generate`, then re-encrypt the Secret through `sops --encrypt` from stdin. Never write the plaintext to disk.

## Storage

PVC `openviking-data` (10Gi, `local-path`, on the WSL ext4 volume) mounted at `/app/.openviking`. Single writer, `Recreate` strategy.

## Security

Runs as UID 1000 with `runAsNonRoot`, `RuntimeDefault` seccomp, no privilege escalation, all capabilities dropped, no ServiceAccount token. The upstream image has no `USER` directive, and the service starts without root.

Callers are limited to `hermes`, `hermes-next`, LiteLLM and the Claude Code relay, by the mesh policies and by `deploy/network`. `hermes-tasks` is refused on purpose. Not applied: a read-only root filesystem, because the app writes to its own tree.

## Verification (done)

- `/health` and `/ready` return 200. Startup logs show MCP endpoint ready with 27 tools.
- Write a memory with a marker through `POST /api/v1/content/write` (`wait: true`), then find it with `POST /api/v1/search/find`. Result: hit contains the marker.
- `kubectl -n openviking rollout restart deployment/openviking`, then the same search: marker still retrievable.
- LiteLLM metrics attribute `embed` and `chat` requests to key alias `openviking`.

Repeat with: write through the verify key, then `search/find` (root keys are rejected with 403 by design).

## Claude Code relay and idle commits (spec 24)

- `claude-gate.yaml` and `claude-gate/gate.py`: the route for Claude Code on the PC, at the fixed ClusterIP `10.43.0.193:8080`. Claude Code holds only the relay's own key. The relay adds the real key and passes an allowlist of REST paths and MCP tools: nothing that deletes, rewrites, or reads keys. It logs method, path and status.
- To set up the PC: `scripts/install-claude-memory.sh`. To cut Claude Code off: change `gate-key` in `deploy/secrets/claude-gate.sops.yaml`.
- Use the ClusterIP on the PC, never a port-forward to `127.0.0.1`: tailscaled passes tailnet connections to loopback ports.
- `ov.conf` `memory.session_auto_commit`: a session left idle is committed without waiting for it to end. It is off by default upstream. The server reads every session's metadata, then waits 300 s. At the default 2 files per second, one pass over 5,409 sessions took about 45 minutes (2027-01-01), so the rate is 50: under 2 minutes. Sessions from before this was on have no commit policy and are left alone.
- Accounts are the boundary, not users: the first user of an account is its admin and can issue keys for every user in it. Private memory therefore has its own account, `hermes-private`.

## Creating a tenant

```sh
# root key stays inside the pod; the returned user_key is shown once
curl -s -H "X-API-Key: $ROOT" -H 'Content-Type: application/json' \
  http://openviking.openviking.svc:1933/api/v1/admin/accounts \
  -d '{"account_id":"<name>","admin_user_id":"<user>"}'
```

## Memory extraction (2026-11-25)

Why sessions were not recorded: every archived Hermes session goes through a memory-extraction step that calls the `vlm` model. That model was the `vision` alias (`qwen2.5vl:3b`, a small vision model) with no retries. 60 sessions failed between 2026-11-19 and 2026-11-21 (41 empty responses and 19 responses that could not be parsed after four attempts each). OpenViking marks each failure with a `.failed.json` next to the session and does not retry it.

- **Model:** `ov.conf` `vlm.model` is now `chat` (LiteLLM alias for Qwen 3.8 27B since 2026-12-31; 35 to 161 s per note). Extraction shares the GPU with chat, and chat allows two parallel requests, so extraction may queue behind a chat request. That is expected: extraction is background work.
- **Watch:** `extraction-watch-cronjob.yaml` runs every six hours in the `openviking` namespace. It mounts the data volume read-only, counts `.failed.json` files from the last 24 hours, and exits non-zero when there are any, so the Job shows as failed. Read the result with `kubectl -n openviking get jobs` and `kubectl -n openviking logs job/<name>`. It runs on the node that holds `openviking-data` (local-path, ReadWriteOnce). The pod shows `Error` on every run that finds a failure; that is the signal, not a bug in the job. Fix the cause below rather than the job.

### Failure causes seen on 2026-12-09 and 2026-12-10

Each `.failed.json` records its `error` text. Of the 157 files on the volume (2026-12-10 ~01:30 UTC), 48 carry the 403 and 109 carry `Connection error.`:

- **403 `key_model_access_denied` (48, from 2026-12-09 01:45 UTC; fixed since, the key now allows `chat`, `embed` and `vision` and `litellm-key-reconcile` keeps it so):** `ov.conf` sends extraction to the `chat` alias, but the LiteLLM key `openviking` only allows `embed` and `vision`. The LiteLLM log says `key not allowed to access model. This key can only access models=['embed', 'vision']. Tried to access chat`. The allowlist lives in the LiteLLM database, not in Git. Fix it with the master key: `POST /key/update` on the `openviking` key with `models` set to `["embed","chat"]` (or the `/key/info` check first). Then confirm a new session gets no new `.failed.json`.
- **`Connection error.` (109, in bursts on 2026-12-09 01:00 to 03:00 UTC and 18:00 UTC to 2026-12-10 01:00 UTC):** the LiteLLM gateway was not reachable from OpenViking. LiteLLM was in CrashLoopBackOff and was recreated at 01:19 UTC after the WSL restart. This is a runtime dependency outage. Once LiteLLM is up, these failures stop, but the files are never retried, so they still count until they age out of the 24-hour window or are re-queued.
- **Link to Hermes:** the Hermes-side watch (`deploy/hermes/jobs/openviking-watch/`) reports parks of the MCP link. Parks were the other cause of lost memories.

**Open after merge:** re-run the extraction for the 60 failed sessions. Nothing re-queues them automatically. Find the OpenViking endpoint that re-queues a session's extraction first (check the API, not guesses), run it on one failed session, check that `memories/` gains a document and that no new `.failed.json` appears, then do the rest.

### 429 contention with the swarm (2026-12-10)

LiteLLM's `chat` model allows two parallel requests (`max_parallel_requests: 2`, unchanged) and answers a third with `429 Deployment has all max_parallel_requests slots in use`. Of the 107 `.failed.json` files from the last 24 hours, 9 carried that 429 (2026-12-10 07:34 to 08:46 UTC, while swarm runs held the slots); the rest were `Connection error.` (LiteLLM outage), the 403 above and 2 unparseable replies. Cause of the 429 losses, read from the installed package (`openviking` 0.5.5):

- Memory extraction runs as a SessionCommit queue job, 8 at a time by default (`queue_workers.session_commit.max_concurrent`), and `vlm.max_concurrent` (4) sets the semantic-summary queue. Both call `chat`, so OpenViking alone could use more than the two slots.
- A 429 is retried (`openai.RateLimitError` maps to `RATE_LIMIT_ERROR`), but with fixed short backoff: `utils/model_retry.py` waits 0.5 s doubling to 8 s with jitter, up to `vlm.max_retries` (was 2) times, and `session.py` wraps the phase in 3 more retries of 1 to 8 s. About 15 s in total against Ollama calls that take 10 to 60 s, so the job failed and OpenViking wrote `.failed.json` and never retried.

Fix in `ov.conf`: `queue_workers.session_commit.max_concurrent` 1 (one extraction at a time), `vlm.max_concurrent` 1, `vlm.max_retries` 10 (the backoff is not configurable; ten retries wait about a minute in total per attempt, times the 4 outer attempts). OpenViking now holds at most two chat calls (one extraction, one summary) and waits out a busy slot instead of failing. Each key was confirmed read: `OpenVikingConfig.from_dict` on the new file in the pod returns 1, 1 and 10, and `service/core.py` passes `queue_workers.session_commit.max_concurrent` to the queue manager and `vlm.max_concurrent` to the semantic queue. A per-key LiteLLM `max_parallel_requests` was not used: it lives in the LiteLLM database, not Git, and would add 429s for OpenViking itself. The swarm was removed on 2027-01-01, so this competition is gone; the settings stay, because Hermes uses the same two slots.
