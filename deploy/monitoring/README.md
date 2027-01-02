# deploy/monitoring

Monitoring (spec 06), namespace `monitoring`. Running, and applied by Flux (stages `monitoring`, `monitoring-extras`, `gpu-exporter`). **Alerts reach nobody yet:** the Telegram bot is not set up, so `AlertmanagerFailedToSendAlerts` fires (see "Alert delivery").

## Chart and pins

- `kube-prometheus-stack` **93.3.0** (HelmRelease `deploy/monitoring/helmrelease.yaml`), Grafana 13.3.1, Prometheus Operator, kube-state-metrics, node-exporter.
- **Disabled:** control-plane scrapes for etcd, controller-manager, scheduler and kube-proxy (k3s embeds them and does not expose them). Verified: no control-plane scrape pools in `/api/v1/targets`.
- **Cross-namespace selection:** ServiceMonitors, PodMonitors and rules are picked up from every namespace.
- **Prometheus:** retention **15d**, size limit **20GiB**, PVC 30Gi on `local-path` (WSL ext4). The size limit is below the PVC, so retention trims before the volume fills. Verified with `/api/v1/status/flags`. The spec's example was 8GB; 20GiB is kept because the PVC already exists at 30Gi.
- **Operator pod** is outside the Istio mesh (`istio.io/dataplane-mode: none`). The kube-apiserver calls its admission webhook, which is not mesh traffic (see `deploy/istio/README.md`).

## GPU metrics on WSL2 (check result)

DCGM is not used: the image has no `dcgmi`, and the spec's fallback is an `nvidia-smi` exporter. Checked on this host:

| Metric | Available | Exporter name |
|---|---|---|
| Memory used / total (MiB) | yes | `gpu_memory_used_mib`, `gpu_memory_total_mib` |
| Utilization (%) | yes | `gpu_utilization_percent` |
| Temperature (C) | yes | `gpu_temperature_celsius` |
| Power (W) | yes | `gpu_power_watts` |
| Per-process VRAM | **no** (`--query-compute-apps` returns nothing on WSL2) | not exported |

Agreement with the host `nvidia-smi`: memory 11012 MiB in both; temperature 40 C in both; power 5.79 W and 5.77 W.

## Exporter (`gpu-exporter/`)

One Python exporter (`exporter.py`, stdlib only) in an image that only has to have `python3` (still the pinned LiteLLM one). It runs on the `nvidia` runtime with `NVIDIA_DRIVER_CAPABILITIES=utility` so `nvidia-smi` is injected. It also asks both llama.cpp servers for `/props`: `model_server_up` and `model_loaded`, per server. That call does not wake a sleeping model; `/slots` does, so nothing may poll it. Port 9400, ServiceMonitor every 30s. The exporter's identity is allowed on Ollama by the mesh policy.

Covered: GPU memory, utilization, temperature, power, and whether each model server is up and its model loaded. Not covered: per-process VRAM, and requests per model.

## Dashboards (`extras/dashboards/`, provisioned from ConfigMaps)

Until 2027-01-01 every panel was empty, because the mesh refused Grafana's calls to Prometheus. Fixed with the policy `prometheus-from-grafana`; Prometheus had the data all along.

- **GPU and models:** VRAM used against total, utilization, temperature, power, model servers up and loaded.
- **Workloads and node:** pod memory and CPU per namespace; node memory against the 24 GiB WSL cap; OOM kills; memory available %.
- **Service mesh (`dsm-mesh`):** ztunnel TCP connections and bytes by destination namespace, istiod up, proxies connected to istiod, istiod xDS pushes per second by type, and for the ingress gateway: up, its xDS link to istiod, memory, and requests per second by response code. Three monitors in `deploy/istio/metrics/metrics.yaml` feed it: a ServiceMonitor for istiod (`:15014`), a PodMonitor for ztunnel (`:15020`) and a PodMonitor for the ingress gateway (Envoy, `:15090`). All three targets are up (verified 2026-11-26). The gateway's request-rate panel stays empty until HTTP traffic passes, because Envoy emits `istio_requests_total` only after the first request.

Loaded by the Grafana dashboard sidecar (label `grafana_dashboard: "1"`), with no manual import. Verified: the sidecar wrote both files and Grafana reloaded (200). Every dashboard ConfigMap carries one file name (`mesh.json`, for example): the sidecar writes `/tmp/dashboards/<key>`, so a second ConfigMap with the same key, such as a leftover from a manual `kubectl apply`, shares that file and the same dashboard uid. Deleting the leftover removes the file for both. Annotate the managed ConfigMap afterwards to make the sidecar write it again (this happened on 2026-11-26 with a stale v1 of the mesh dashboard).

## Alert rules (`extras/alerts.yaml`)

| Alert | Expression | For |
|---|---|---|
| `GpuVramAbove15GiB` | VRAM used > 15360 MiB | 5m |
| `GpuTemperatureHigh` | GPU temperature > 83 C | 5m |
| `ModelServerDown` | `model_server_up == 0` for a server, or absent. Also fires while the GPU is freed with `gpu.sh off` | 5m |
| `WslMemoryPressure` | available memory < 10% of the WSL VM | 10m |
| `NodeOomKill` | `increase(node_vmstat_oom_kill[10m]) > 0` | none |
| `PvcUsageAbove85Percent` | used / capacity > 0.85 | 10m |
| `PodCrashLooping` | restarts > 3 in 15m (stack namespaces) | none |
| `CronJobFailing` (`extras/job-alerts.yaml`) | the newest failed run started after the last success | 15m |
| `JobFailed` (`extras/job-alerts.yaml`) | a failed Job that no CronJob owns | 15m |
| `MaintainerLastRunFailed`, `MaintainerStale` (`extras/maintainer-alerts.yaml`) | the repo maintainer failed, or has not succeeded for too long | see the file |
| `NightlySpecterStale`, `NightlySpecterLastRunFailed`, `NightlySpecterRepeatedFailures` (`extras/nightly-alerts.yaml`) | the nightly job, once it is scheduled | see the file |

The chart's `KubeJobFailed` is switched off. It fires for as long as a failed Job object exists, so it kept reporting CronJobs that had recovered days before.

## Alert delivery (spec 23)

Prometheus sends to Alertmanager, which sends straight to Telegram. Hermes and the Squid proxy are not involved, so a fault in either is still reported.

- **Sent:** everything except `Watchdog` (always firing by design), `InfoInhibitor` and severity `info`. Alerts are grouped by name and namespace, repeated every 24 h, and a message follows when they clear.
- **Credentials:** the optional Secret `alertmanager-telegram` (keys `bot-token`, `chat-id`). Without it Alertmanager is Ready but cannot deliver, and `AlertmanagerFailedToSendAlerts` fires in Prometheus. The owner adds it with `scripts/setup-telegram.sh`, which asks for the token, finds the chat id, encrypts both with SOPS and opens a pull request. No restart is needed after the merge.
- **Network:** `alertmanager-networkpolicy.yaml` allows cluster DNS and port 443 on 149.154.160.0/20 (Telegram's block that holds `api.telegram.org`), nothing else. Inbound, only Prometheus may connect.

Send a test alert through the whole cluster path. It arrives after about a minute, and the "resolved" message about 5 to 15 minutes later:

```sh
kubectl -n monitoring exec alertmanager-kube-prometheus-stack-alertmanager-0 -c alertmanager -- \
  amtool --alertmanager.url=http://127.0.0.1:9093 alert add alertname=TestAlert severity=warning --annotation=summary="Test alert"
```

If it does not arrive, read the reason with `kubectl -n monitoring logs alertmanager-kube-prometheus-stack-alertmanager-0 -c alertmanager | grep -i telegram`.

## Fire tests (run 2026-11-16)

| Test | Method | Result |
|---|---|---|
| VRAM above threshold | temporary rule `max(gpu_memory_used_mib) > 100` | **firing**, value 11012 MiB |
| Crash-looping pod | pod exiting 1 in `monitoring` (4 restarts) | `PodCrashLooping` **firing** |
| PVC fill | temporary rule with threshold 0.0001 on the Prometheus PVC | **firing** |

Notes on the PVC test: `local-path` reports the host filesystem's capacity (about 950 GB), so filling 85% of a PVC is not practical on this host. The test lowers the threshold to prove the rule fires. The real threshold is unchanged. All three temporary rules were removed.

## Persistence

Prometheus restarted: a 30-minute window of samples still returns (60 samples, the oldest 1802 s old). Grafana data is on its PVC.

## Footprint (measured with `kubectl top`, 2026-11-16)

| Pod | CPU | Memory |
|---|---|---|
| Prometheus | 13m | 522Mi (limit 2Gi, request 512Mi) |
| Grafana | 12m | 528Mi |
| kube-state-metrics | 1m | 46Mi |
| Prometheus operator | 2m | 30Mi |
| node-exporter | 1m | 16Mi |
| gpu-exporter | 2m | 12Mi |
| **Total** | **about 31m** | **about 1.15 GiB** |

No GPU memory is used by the stack. The exporter only runs `nvidia-smi`.

## Exposure

- Prometheus: ClusterIP only. No Ingress, no hostPort.
- Grafana: `grafana.localhost` through the Istio ingress gateway (`extras/grafana-route.yaml`), with policies allowing only the ingress gateway and Prometheus on port 3000. Verified: the login page returns 200 through the gateway.
- **Not verified:** unreachable from another LAN host (needs a second device); a Windows browser test; the Grafana admin password is from the `grafana-admin` SOPS Secret (not the default).

## Change it

Edit the files and merge; Flux applies them. Then open `http://grafana.localhost`. The admin password is in the Secret `grafana-admin`.
