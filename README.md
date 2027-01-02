# dsm-shai

A private AI server on one PC: k3s in WSL2, one NVIDIA RTX 4080, and everything deployed from this repository by Flux. Merging to `main` changes the running system.

## What runs

| Part | What it does |
|---|---|
| **Claude Code over Remote Control** | The front door. Open a session from the Claude app on the phone; it runs on the PC, on the owner's Claude plan ([spec 24](./specs/24-front-door-memory.md)). |
| **Hermes 0.23.1** (`hermes`) | The live agent. It shares its memory with Claude Code, so what is said to it can reach Anthropic. |
| **Hermes 1.1.3, private** (`hermes-next`) | The owner's private chat, with its own memory that nothing else reads ([spec 26](./specs/26-hermes-1x.md)). Waits for the Telegram bot. |
| **Hermes 1.1.3, delegated** (`hermes-tasks`) | Does tasks that Claude Code hands over. No memory. |
| **OpenViking** | The memory of the agents. |
| **llama.cpp** | The local models: Qwen 3.8 27B for chat on the graphics card, and a small one for search on the processor. |
| **Repo maintainer** | Every 15 minutes, checks automated pull requests. It merges good ones in three other repositories and only comments in this one. |
| **Watchdog, audits, digest** | Look for faults, repair a short list of them, and report ([spec 27](./specs/27-healing-audits.md)). |
| **Improvement loop** | Learns from failed turns, and tries one change a week. A winner becomes a pull request ([spec 29](./specs/29-improvement-loop.md)). |
| **Backups** | Nightly, encrypted, to the C: drive and to a private bucket ([spec 23](./specs/23-safety-net.md)). |
| **Squid, network policies** | Who may call whom, and which internet hosts the agents can reach. |
| **Prometheus, Grafana, Alertmanager** | Metrics, dashboards and alerts. |

Hermes and everything in the cluster use local models, with one exception: the Haiku wrapper (spec 12). No Anthropic API key is used anywhere.

Open WebUI, the swarm, LiteLLM, Ollama and two small helper services were removed on 2027-01-01, and Istio on 2027-01-02 ([spec 28](./specs/28-remove-old-parts.md)).

## Use it

- **From the phone:** open the Claude app and start a session in `dsm-shai`.
- **On the PC, in a browser:** `http://grafana.localhost` and `http://realm.localhost`.
- **Is everything fine?** `bash scripts/heal.sh --check` looks at the whole system and changes nothing.
- **Stop all autonomous work:** `bash scripts/pause-all.sh`. Put it back with `--resume`.
- **Give the GPU to a game:** `scripts/gpu.sh off`, and `scripts/gpu.sh on` afterwards (`/gpu off` and `/gpu on` in the Hermes chat). The chat model also unloads by itself after 5 idle minutes.
- `make help` lists the other commands. `make test` runs every offline test.

## Undo a change

- **One change:** revert its pull request. Flux applies the revert.
- **Everything since the removals began:** tag [`v1.0.0`](https://github.com/dsm0014/dsm-shai/releases/tag/v1.0.0) is the full stack before them. `git restore --source=v1.0.0 --staged --worktree .`, then commit it through a pull request.
- Git restores configuration, not data. For data, see [`docs/restore.md`](./docs/restore.md).

## Documentation

| Read | For |
|---|---|
| [`docs/architecture.md`](./docs/architecture.md) | How the parts fit together |
| [`deploy/README.md`](./deploy/README.md) | What each directory deploys, and building the cluster from nothing |
| [`scripts/systemd/README.md`](./scripts/systemd/README.md) | Everything that runs on the PC outside the cluster, with its timers |
| [`deploy/network/README.md`](./deploy/network/README.md) | Who may call whom, and how to test it |
| [`docs/restore.md`](./docs/restore.md) | Getting data back, also when the PC is gone |
| [`docs/secrets.md`](./docs/secrets.md) | Adding, changing and rotating secrets |
| [`docs/tracking-a-repo.md`](./docs/tracking-a-repo.md) | Putting another repository under the maintainer |
| [`docs/independent-review.md`](./docs/independent-review.md) | The weekly cloud review (not set up yet) |
| [`docs/ci-checks.md`](./docs/ci-checks.md) | What `make check` enforces |
| [`docs/glossary.md`](./docs/glossary.md) | Terms |
| [`docs/history/`](./docs/history/README.md) | Old measurements and decisions |
| [`specs/00-index.md`](./specs/00-index.md) | Every spec and its status |
| [`.specter/tasklist.md`](./.specter/tasklist.md) | What is still to do |
| [`CLAUDE.md`](./CLAUDE.md) | Rules and limits for working in this repository |
