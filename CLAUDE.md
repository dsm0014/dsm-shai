# CLAUDE.md

`dsm-shai` (self-hosted AI) is a local AI stack on Kubernetes: Hermes Agent (Nous Research), OpenViking (agent memory) and local models, with Claude Code over Remote Control as the front door. `docs/architecture.md` shows how the parts fit. A merge to `main` changes the running system within 10 minutes, because Flux applies it.

## Target Hardware (verified 2027-01-01)

- CPU: Intel i7-13700KF (16C/24T)
- GPU: NVIDIA RTX 4080, 16 GB VRAM (driver 610.x, CUDA 13.x exposed to WSL2)
- RAM: 32 GB host; WSL2 gets 24 GB and 20 threads (`windows/wslconfig.example`)
- Disk: WSL ext4 volume ~780 GB free; keep model and PVC storage inside WSL, not on `/mnt/c`
- Host: Windows 11 + WSL2 (Debian), k3s single node, Docker Desktop for image builds. Containers in Docker Desktop cannot reach ClusterIPs.

## Design Constraints

- One 16 GB GPU holds the chat model alone (27B at 3 bits, about 13 GB with its context). The embedding model runs on the CPU. The server unloads the chat model after 5 idle minutes; nothing that runs on a timer may call its `/slots`, which loads it again.
- Dense models of 30B+ do not fit. The 27B chat model fits because it is a 3-bit file. The mixture-of-experts model Qwen4-35B-A3B lost the trial against it (spec 25).
- Agent context is 98304 tokens in the live Hermes (it must equal `-c` in `deploy/llamacpp/model.args`) and 65536 in the 1.x instances; KV cache counts against the VRAM budget.
- Hermes and everything in the cluster run on local models; no cloud model providers there. Two exceptions, both on the owner's Claude plan login, never an Anthropic API key. First (spec 24, owner decision 2027-01-01): Claude Code on the PC, reached from the Claude app through Remote Control, is the front door, so its chats and the memories recalled into them go to Anthropic. The live Hermes shares that memory, so what is said to it can go there too. Private work belongs in `hermes-next`, the private chat on the local model, which has its own OpenViking account. Second (spec 12): Claude Haiku through the Claude Code CLI on the owner's subscription (no API key, no API credits), callable only from the Hermes pod via `claude-haiku.sh`; LiteLLM never gets an Anthropic provider. Spec 15 adds a research mode to that wrapper (only `WebSearch` and `WebFetch`, through an open-web proxy listener), and Discord as the chat interface (outbound only, owner allowlist).
- Istio (ambient mode) provides mTLS, authorization, the single ingress gateway and hostname-level egress control (spec 08). The hermes pod leaves the cluster only through the Squid proxy (`deploy/istio/egress/`): a restricted listener (GitHub, Anthropic, Discord), an open-web listener used only by Haiku research, and a listener for `hermes-next` and `hermes-tasks` (GitHub, Telegram). `hermes-next` is the owner's private chat: never read its pod, volume or logs from a Claude session, and never give `hermes-tasks` (delegated work) access to its data. Traefik is disabled. Istio is planned to go (spec 28), so `deploy/network` repeats its rules as network policies. Change both together and run `python3 scripts/network-matrix.py`. A new pod is refused for its first seconds: a job must wait or try again.
- Flux (spec 10) is the delivery mechanism for everything in-cluster: ordered `dependsOn` rollout, in-cluster SOPS decryption, drift correction. The repo is public on GitHub, so never commit plaintext secrets or personal data; ciphertext only, scanned before commit.
- llama.cpp (`deploy/llamacpp`) serves the models. It has no keys: the network policies decide who may call it. LiteLLM and Ollama are installed but idle, and go next (spec 28).

## Conventions

- **When you add, change or remove a part, update its documentation in the same pull request:** its `deploy/*/README.md`, `docs/architecture.md`, the README's table, `docs/secrets.md` and `scripts/systemd/README.md` where they name it, and the spec's status in both places. Old measurements go to `docs/history/`.
- Worktrees go inside this repository, under `.claude/worktrees/`.

- Specs live in `specs/`, numbered sequentially (`NN-<slug>.md`) with Status, Purpose, Behavior, Acceptance Criteria. Update `specs/00-index.md` with each new spec.
- Specs are authored with `/new-spec` (claude-specter) and implemented with `/do-spec`.
- The task list (`.specter/tasklist.md`) holds only work still to do. When a task list is completed, archive it to `.specter/archive/` as a dated decision log and start the next list from the remaining work only. The new list does not repeat, summarise or link earlier lists; history lives in the archive.
- Kubernetes manifests are Helm/Kustomize under `deploy/`; scripts under `scripts/`.
- Diagrams in docs are mermaid blocks (` ```mermaid `), where a diagram helps at all. Do not draw boxes in ASCII and do not rely on hand-aligned spacing. A plain file tree is fine as a text block.
