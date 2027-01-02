# dsm-shai

Self-hosted autonomous AI on Kubernetes: Ollama + OpenViking + Hermes Agent.

dsm-shai is a local autonomous AI stack that runs on k3s inside WSL2. It combines:

- **Ollama** for local model inference
- **OpenViking** for agent memory
- **Hermes Agent** as the autonomous agent
- **LiteLLM gateway** for model routing
- **Istio ambient mesh** for service networking
- **Flux** for GitOps-driven deployment
- **Prometheus and Grafana** for monitoring

## Hardware

The stack targets one NVIDIA RTX 4080 with 16 GB VRAM. Hermes and the cluster run on local models. Two things use the owner's Claude plan (no API key): Claude Code over Remote Control, which is the front door ([spec 24](./specs/24-front-door-memory.md)), and the Haiku wrapper (spec 12). Hermes 0.23.1 and Claude Code share one memory, so what is said to that Hermes can reach Anthropic. The private chat (`hermes-next`, [spec 26](./specs/26-hermes-1x.md)) has its own memory, which neither can read.

## How work gets done

- Specs live in the `specs/` folder. They are driven by the `/new-spec` and `/do-spec` commands.
- The task list is kept in `.specter/tasklist.md`.
- The repository maintainer checks automated pull requests and merges the good ones in three other repositories.

## Commands

- `make test` runs the test suite.
- `bash scripts/heal.sh --check` checks the whole system and changes nothing ([spec 27](./specs/27-healing-audits.md)).
- `bash scripts/pause-all.sh` stops all autonomous work, and `--resume` puts it back.
- `make help` lists the available make targets.

## Documentation

- [`docs/architecture.md`](./docs/architecture.md): one-page architecture overview
- [`docs/ci-checks.md`](./docs/ci-checks.md): CI checks
- [`docs/independent-review.md`](./docs/independent-review.md): weekly cloud review, prompt and setup
- [`docs/restore.md`](./docs/restore.md): restore procedure
- [`CLAUDE.md`](./CLAUDE.md): hardware and design constraints
- [`specs/00-index.md`](./specs/00-index.md): build plan
