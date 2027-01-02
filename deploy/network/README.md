# deploy/network

Who may call whom, as Kubernetes network policies (spec 28 step 5). Live since 2027-01-01; they replaced the rules of Istio, which is gone since 2027-01-02.

- Eight namespaces start closed (`default-deny-ingress`). Each service then names its callers in a policy called `<service>-callers`.
- What a pod may call is set beside the pod: `egress-networkpolicy.yaml` in the directories of Hermes and OpenViking, `networkpolicy.yaml` in `hermes-next` and `realm`, and the one for Alertmanager in `monitoring`.

| Service | Port | Callers |
|---|---|---|
| Chat model (llama.cpp) | 8080 | OpenViking, the three Hermes instances, the metrics exporter. Set in `deploy/llamacpp/networkpolicy.yaml` |
| Embedding model (llama.cpp) | 8080 | OpenViking, the metrics exporter. Same file |
| OpenViking | 1933 | `hermes`, `hermes-next`, the Claude Code relay. Not `hermes-tasks`. |
| Claude Code relay (`claude-gate`) | 8080 | no pod; only the PC itself |
| Hermes metrics | 9101 | Prometheus |
| realm | 8080 | the router (`deploy/web`), Prometheus |
| Squid | 3128, 3129 | `hermes` |
| Squid | 3130 | `hermes-next`, `hermes-tasks` |
| Grafana | 3000 | the router (`deploy/web`), Prometheus |
| Prometheus | 9090 | itself, Grafana, the realm |
| Alertmanager | 9093 | Prometheus |
| The canary in `ops` | none | nobody |

## Test it

```sh
python3 scripts/network-matrix.py            # prints only the differences; about 20 seconds
python3 scripts/network-matrix.py --table    # prints every connection
```

It tries about 90 connections from 7 running pods, the forbidden ones included, and compares them with the expected result. Run it after every change here.

## Things to know

- **A new pod is refused for its first few seconds.** The firewall has to learn its address first. A job that calls something at once must try again; the repo maintainer failed on this until it waited for the proxy (#398). The test above does not see it, because it uses pods that already run.
- **A call needs both sides:** the callee admits the caller, and the caller has egress to it. On 2027-01-01 the relay for Claude Code lost the memory for half an hour because only its callee had the rule (#410).
- **Traffic between pods is not encrypted.** It never leaves this PC.
- **The PC itself is not limited** by these rules: health probes, the API server and `gateway-forward.service` always get through.
- **Callers are matched by label.** A pod with the label `app.kubernetes.io/name: hermes` counts as Hermes; the maintainer's job pods use that on purpose.
- `open-webui` keeps its closed rule because its volume is kept until 2027-01-31.
