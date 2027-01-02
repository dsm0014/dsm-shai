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
            llm["LiteLLM<br/>+ Postgres"]
            ollama["Ollama<br/>(GPU)"]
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
    live & next & tasks --> llm
    ov --> llm --> ollama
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

All local models share one GPU with 16 GB. Hermes calls them by alias, through LiteLLM.

| Alias | Model | Notes |
|---|---|---|
| `chat` | Qwen 3.8 27B, 3-bit | context 98304 tokens; about 46 tokens per second when measured at 65536; unloaded after 10 idle minutes |
| `embed` | `nomic-embed-text` | always loaded, about 0.3 GB |
| `vision` | `qwen2.5vl:3b` | loaded on demand, in place of the chat model |

One generation runs at a time, and LiteLLM refuses a third request to `chat`. A model of 30B or more does not fit as a dense model. Whether a mixture-of-experts model with part of its weights in RAM does better is being measured now (spec 25, not written up yet). Two cloud exceptions, both on the owner's Claude plan: Claude Code itself, and the Haiku wrapper in the live Hermes pod (spec 12).

**Known fault:** cancelling a Hermes task does not stop the model. LiteLLM keeps its connection to Ollama, so the reply is generated to the end and holds the GPU (11 minutes in one case, 2027-01-01). To free it, restart the model server: `kubectl -n ollama rollout restart deploy/ollama --field-manager=flux-client-side-apply` (without that option Flux restarts it a second time).

## Network

- **In:** one gateway, reachable from this PC only. It serves `grafana.localhost` and `realm.localhost` and answers 404 to everything else. `gateway-forward.service` makes it reachable from a Windows browser.
- **Between services:** two layers that say the same thing. Istio checks the identity of the caller and encrypts the traffic. The network policies in [`deploy/network`](../deploy/network/README.md) check the caller's pod, so that Istio can be removed.
- **Out:** the agents reach the internet only through Squid, which allows named hosts ([`deploy/istio/egress`](../deploy/istio/egress/README.md)). Alertmanager may reach Telegram, and Flux has its own route to GitHub.

## Watching and repairing

Scripts check, Claude only diagnoses, and something outside the PC notices if all of it stops ([spec 27](../specs/27-healing-audits.md)).

1. The **watchdog** runs every 5 minutes, without a model. It can restart a few services, unload the model and re-sync Flux, at most twice per fault. As installed it only reports; `HEAL_MODE=auto` turns repairs on.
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
| **Private chat and delegated tasks** | volumes `hermes-next-home`, `hermes-tasks-home` | **no, not yet** |
| Metrics, model files | volumes of Prometheus and Ollama | no, on purpose |
| Open WebUI (removed) | volume `open-webui-data`, kept until 2027-01-31 | last one is tagged `v1.0.0` |

Backups go to an encrypted restic repository on the C: drive and then to a private bucket. See [`restore.md`](restore.md).
