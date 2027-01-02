# deploy/network

Who may call whom, as Kubernetes network policies (spec 28 step 5, live since 2027-01-01). They repeat what Istio's policies allow, so that Istio can be removed. Until then, a call must pass both.

- Eight namespaces start closed (`default-deny-ingress`). Each service then names its callers in a policy called `<service>-callers`.
- What a pod may call is set beside the pod: `egress-networkpolicy.yaml` in the directories of Hermes, LiteLLM and OpenViking, `networkpolicy.yaml` in `hermes-next` and `realm`, and the one for Alertmanager in `monitoring`.

| Service | Port | Callers |
|---|---|---|
| Chat model (llama.cpp) | 8080 | OpenViking, the three Hermes instances, the metrics exporter. Set in `deploy/llamacpp/networkpolicy.yaml` |
| Embedding model (llama.cpp) | 8080 | OpenViking, the metrics exporter. Same file |
| Ollama | 11434 | LiteLLM, the metrics exporter, the jobs in its own namespace. Scaled to zero |
| LiteLLM | 4000 | its own key job, Prometheus. Its old callers are still listed, but their own rules no longer let them out to it |
| LiteLLM's Postgres | 5432 | LiteLLM |
| OpenViking | 1933 | `hermes`, `hermes-next`, the Claude Code relay, LiteLLM. Not `hermes-tasks`. |
| Claude Code relay (`claude-gate`) | 8080 | no pod; only the PC itself |
| Hermes API | 8642 | LiteLLM |
| Hermes metrics | 9101 | Prometheus |
| realm | 8080 | the ingress gateway, Prometheus |
| Squid | 3128, 3129 | `hermes` |
| Squid | 3130 | `hermes-next`, `hermes-tasks` |
| Grafana | 3000 | the ingress gateway, Prometheus |
| Prometheus | 9090 | itself, Grafana, the realm |
| Alertmanager | 9093 | Prometheus |
| The canary in `ops` | none | nobody |

## Test it

```sh
python3 scripts/network-matrix.py            # prints only the differences; about 20 seconds
python3 scripts/network-matrix.py --table    # prints every connection
```

It tries 117 connections from 8 running pods, the forbidden ones included, and compares them with the expected result. Run it after every change here or in `deploy/istio/policies`. On 2027-01-01 it found no difference.

## Things to know

- **A new pod is refused for its first few seconds.** The firewall has to learn its address first. A job that calls something at once must try again; the repo maintainer failed on this until it waited for the proxy (#398). The test above does not see it, because it uses pods that already run.
- **Port 15008 is Istio's tunnel.** While Istio runs, every call between meshed pods arrives on it, so each rule allows it and Istio checks the real port. Remove these lines together with Istio.
- **The PC itself is not limited** by these rules: health probes, the API server and `gateway-forward.service` always get through.
- **Callers are matched by label.** A pod with the label `app.kubernetes.io/name: hermes` counts as Hermes; the maintainer's job pods use that on purpose.
- `open-webui` keeps its closed rule because its volume is kept until 2027-01-31.
