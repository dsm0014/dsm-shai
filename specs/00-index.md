# Specs Index

Status as of 2027-01-01. "DONE" means every acceptance criterion is verified. "PARTIAL" means the stated open items remain. "REMOVED" means the part no longer runs and the spec is history. The open items are listed in `.specter/tasklist.md`. The closed build list and decisions log are in `.specter/archive/`.

| # | Spec | Status | Open items |
|---|------|--------|-----------|
| 01 | [Platform Foundation](./01-platform-foundation.md) | IN PROGRESS | `wsl --shutdown` restart test (not run from inside the distro); second run of the install scripts as a no-op (needs sudo) |
| 02 | [Ollama Inference](./02-ollama-inference.md) | DONE | Chat model Qwen 3.8 27B, 3-bit, context 98304 (see the amendments). Planned to be replaced (spec 28 step 4) |
| 03 | [OpenViking Context Service](./03-openviking-context.md) | DONE | Read-only root filesystem (not in the spec's criteria) |
| 04 | [Hermes Agent](./04-hermes-agent.md) | PARTIAL | Running. Browser tools and the LiteLLM MCP gateway are out of scope (decided); the acceptance boxes still need ticking against the README |
| 05 | [Web UI Ingress](./05-web-ui-ingress.md) | REMOVED | Removed 2027-01-01 with Open WebUI (spec 28 step 1); the gateway now serves only Grafana and the realm |
| 06 | [Observability](./06-observability.md) | PARTIAL | Reachability from Windows and from a second LAN device. Dashboards were empty until 2027-01-01 (the mesh refused Grafana); fixed |
| 07 | [Secrets Management and Backup/Restore](./07-secrets-backup.md) | PARTIAL | Live and fresh-cluster restore; k3s datastore snapshot (needs root); `wsl --export` not run; prune not yet observed |
| 08 | [Istio Service Mesh](./08-istio-service-mesh.md) | PARTIAL | Running; the acceptance boxes still need ticking. Planned to be removed (spec 28 step 5) |
| 09 | [LiteLLM Gateway](./09-litellm-gateway.md) | PARTIAL | Running with all consumers. Not checked: virtual keys surviving a Postgres restore. Planned to be removed (spec 28 step 3) |
| 10 | [GitOps with Flux](./10-flux-gitops.md) | PARTIAL | CI secret scan stays inactive (the `workflow` token scope is not added; the pre-commit scan is active) |
| 11 | [Nightly Specter Improvement](./11-nightly-specter-improvement.md) | PARTIAL | Built; the GitHub token is in place (expires 2027-02-14) and the target is a rehearsal copy. Open: the rehearsal, a Kubernetes CronJob to run it (Hermes cron cannot carry the token), go-live |
| 12 | [Claude Haiku via Claude Code CLI](./12-anthropic-litellm-key.md) | IN PROGRESS | Live and in use by the maintainer. Open: one `vision` request through LiteLLM. Subscription only, no API key |
| 13 | [Hermes Swarm Orchestration](./13-hermes-swarm-orchestration.md) | REMOVED | Removed 2027-01-01 with the swarm (spec 28 step 2); the text is history |
| 14 | [Autonomous Repo Work via the Swarm](./14-swarm-repo-work.md) | REMOVED | Removed 2027-01-01 with the swarm (spec 28 step 2); the text is history |
| 15 | [Hermes on Discord, Swarm Commands and Haiku Web Research](./15-hermes-discord.md) | IN PROGRESS | Egress and the Haiku research mode are live and checked (2026-11-26). The Discord side is not built, and its swarm commands have nothing left to start |
| 16 | [Repo Maintainer Loop](./16-repo-maintainer-loop.md) | IN PROGRESS | Runs every 15 minutes: observes here, merges in three other repositories, starts no work. Open: branch protection on `etsy-fishing-shop` |
| 17 | [Realm (dsm-realm View and Command Path)](./17-realm.md) | DONE | Rolled out by Flux and live-checked 2026-12-10 |
| 19 | [Skill Tasks (Haiku with the owner's Claude Code skills)](./19-skill-tasks.md) | REMOVED | Removed 2027-01-01 with the swarm (spec 28 step 2); the text is history |
| 20 | [Richer Task-List Workloads](./20-richer-task-workloads.md) | PLANNED | On hold: it builds on the removed swarm. Nothing built |
| 21 | [Hermes from the Phone (Tailscale and Open WebUI)](./21-hermes-phone-access.md) | REMOVED | Removed 2027-01-01 with Open WebUI (spec 28 step 1). The phone path is now Remote Control (spec 24) and Telegram (spec 26) |
| 22 | [Model Slot Status and Release](./22-ops-slot-control.md) | REMOVED | Removed 2027-01-01 (spec 28 step 1); the watchdog (spec 27) took over |
| 23 | [Safety Net: Off-PC Backup and Alerts](./23-safety-net.md) | IN PROGRESS | Off-PC copy, restore drill and alerts run. Open: the first scheduled copy and drill; a backup of the 1.x Hermes volumes; the owner's Telegram bot and outside monitor |
| 24 | [Front Door and Shared Memory](./24-front-door-memory.md) | IN PROGRESS | Remote Control and shared memory are live. Open: a session from the phone; a WSL restart |
| 25 | [Model Trial: Qwen4 and llama.cpp](./25-model-trial.md) | DONE | Keep Qwen 3.8 27B; serve it with llama.cpp in place of Ollama (spec 28 steps 3 and 4). Open: `gpu.sh off` with the new probe live |
| 26 | [Hermes 1.x Beside the Live One](./26-hermes-1x.md) | IN PROGRESS | Live, private and delegated work apart; open: the owner's Telegram bot, the one-week gate |
| 27 | [Healing and Audits](./27-healing-audits.md) | IN PROGRESS | Watchdog, audits, full test and fire drill run live. Repairs are report-only until `HEAL_MODE=auto`. Open: messages (Telegram bot), the memory part of the full test |
| 28 | [Remove the Old Parts](./28-remove-old-parts.md) | IN PROGRESS | Gone: Open WebUI, the ops service, the swarm, env-health. Next: LiteLLM and Ollama (llama.cpp can replace them, spec 25), then Istio. Tag `v1.0.0` is the state before |

Numbers 18 (image generation) and 29 (improvement loop) are reserved. 25 is the model trial, which is running and not written up yet.

## Measured footprint (2027-01-01, `kubectl top`)

| Part | Memory |
|---|---|
| Monitoring | 1.9 GiB |
| Hermes: the live one, private chat, delegated tasks, realm | 1.1 GiB |
| Ollama, with only the embedding model loaded | 1.0 GiB |
| OpenViking and the relay | 0.9 GiB |
| LiteLLM and Postgres | 0.9 GiB |
| Istio | 0.3 GiB |
| Flux, Squid, k3s and the rest | 0.6 GiB |

On the GPU, the chat model takes 13.0 GB at 98304 tokens of context and the embedding model 0.3 GB. With nobody using it, the GPU sits near 0.2% load and 5 to 12 W (hourly averages, 2026-12-18 to 2027-01-01).

## WSL2 GPU metrics

DCGM is not used. The `nvidia-smi` exporter reports memory used and total, utilization, temperature, power and clocks. Per-process VRAM is not available on WSL2. See `deploy/monitoring/README.md`.
