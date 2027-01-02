# Architecture

How the parts of `dsm-shai` fit together, as of 2027-01-01. Details are in the README of each directory and in the [specs](../specs/00-index.md).

## The whole system

```mermaid
flowchart TB
    phone["Claude app on the phone"] --> rc
    subgraph pc["The PC: Windows 11, WSL2, RTX 4080"]
        rc["Claude Code<br/>(Remote Control service)"]
        timers["Host timers<br/>watchdog, audits, backup,<br/>digest, heartbeat"]
        browser["Browser<br/>grafana.localhost, realm.localhost"]
        subgraph k3s["k3s cluster"]
            gw["Istio ingress gateway"]
            gate["claude-gate<br/>(relay)"]
            live["hermes 0.23.1<br/>+ repo maintainer"]
            next["hermes-next<br/>(private chat)"]
            tasks["hermes-tasks<br/>(delegated work)"]
            ov["OpenViking<br/>(memory)"]
            chat["llama.cpp chat<br/>(GPU)"]
            embed["llama.cpp embed<br/>(CPU)"]
            squid["Squid<br/>(the way out)"]
            web["Grafana, realm"]
        end
    end
    net["GitHub, Anthropic, Discord, Telegram"]

    rc --> gate --> ov
    rc -- "ask-hermes skill" --> tasks
    browser --> gw --> web
    live --> ov
    next -- "own account" --> ov
    live & next & tasks --> chat
    ov --> chat & embed
    live & next & tasks --> squid --> net
    timers -. check, back up .-> k3s
```

Flux reads `main` every 10 minutes and applies it. `flux reconcile source git flux-system` does it now. Nothing else should change the cluster.

## Who remembers what

| Who | Memory | Can its content reach Anthropic? |
|---|---|---|
| Claude Code in this repository | OpenViking account `hermes`, through the relay | yes, always |
| `hermes` (0.23.1) | the same account | yes, because Claude Code recalls from it |
| `hermes-next` | its own account, `hermes-private` | no |
| `hermes-tasks` | none | yes, its results go back to Claude Code |

## Models

Two llama.cpp servers ([`deploy/llamacpp`](../deploy/llamacpp/README.md)). The chat model has the 16 GB GPU to itself.

| Server | Model | Notes |
|---|---|---|
| `chat` | Qwen 3.8 27B, 3-bit | context 98304 tokens; writes 53 to 87 tokens per second; unloaded after 5 idle minutes |
| `embed` | `nomic-embed-text` | on the CPU, always loaded, about 0.6 GB of RAM |

One reply is written at a time and the rest wait. Qwen4-35B-A3B was tried and lost narrowly ([spec 25](../specs/25-model-trial.md)). Nothing reads images any more: the only model for it went with Ollama, and nothing called it. Two cloud exceptions, both on the owner's Claude plan: Claude Code itself, and the Haiku wrapper in the live Hermes pod (spec 12).

LiteLLM and Ollama are still installed, idle, until they are removed ([spec 28](../specs/28-remove-old-parts.md)).

## Network

- **In:** one gateway, reachable from this PC only. It serves `grafana.localhost` and `realm.localhost` and answers 404 to everything else. `gateway-forward.service` makes it reachable from a Windows browser.
- **Between services:** two layers that say the same thing. Istio checks the identity of the caller and encrypts the traffic. The network policies in [`deploy/network`](../deploy/network/README.md) check the caller's pod, so that Istio can be removed.
- **Out:** the agents reach the internet only through Squid, which allows named hosts ([`deploy/istio/egress`](../deploy/istio/egress/README.md)). Alertmanager may reach Telegram, and Flux has its own route to GitHub.

## Watching and repairing

Scripts check, Claude only diagnoses, and something outside the PC notices if all of it stops ([spec 27](../specs/27-healing-audits.md)).

1. The **watchdog** runs every 5 minutes, without a model. It can restart a few services, the model server included, and re-sync Flux, at most twice per fault. As installed it only reports; `HEAL_MODE=auto` turns repairs on.
2. **Audits and tests** run on their own timers: security, plan use, memory, a full test four times a day, and a monthly fire drill. They, and the watchdog, are listed in [`scripts/systemd/README.md`](../scripts/systemd/README.md).
3. **Messages** go to Telegram: alerts, and a digest every morning. Until the owner sets up the bot, they go to a log file only.
4. The **heartbeat** calls an outside monitor every minute. It is not set up yet.

## Data and backups

| Data | Where | In the nightly backup |
|---|---|---|
| Live Hermes: sessions, skills, state of the maintainer | volume `hermes-home` | yes |
| Agent memory | volume `openviking-data` | yes |
| Grafana | volume `kube-prometheus-stack-grafana` | yes |
| LiteLLM keys and spend | volume `data-postgres-0` | yes, as a database dump |
| Age key, Istio CA | Secrets | yes |
| Private chat and delegated tasks | volumes `hermes-next-home`, `hermes-tasks-home` | yes |
| Metrics, model files | the Prometheus volume, `~/models` on the PC | no, on purpose: `scripts/fetch-models.sh` downloads the models again |
| Open WebUI (removed) | volume `open-webui-data`, kept until 2027-01-31 | last one is tagged `v1.0.0` |

Backups go to an encrypted restic repository on the C: drive and then to a private bucket. See [`restore.md`](restore.md).
