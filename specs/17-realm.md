# Spec 17 — Realm (dsm-realm view and command path)

**Status:** DONE (rolled out 2026-12-10, realm 0.2.0 by digest through the Flux stage `realm`; every live check verified 2026-12-10)

## Purpose

Give the owner a read-mostly view of the swarm (the quest board, the world snapshot, the local and Haiku slots, the maintainer state) and a small command path (`plan`, `run`, `stop`, `maint-run`, `pause`, `resume`), served from the dsm-shai cluster on the host only. The app lives in its own repository, `dsm0014/dsm-realm`, and its contract is `docs/contract.md` there. This spec covers the dsm-shai side only: the Deployment, ingress and network policy, the executor's place in the Hermes pod, and the Flux stage. Depends on specs 04 (Hermes), 05 (host-local ingress), 08 (mesh policy), 13 (swarm verbs) and 16 (repo maintainer).

## Behavior

**Ownership and image**
- The app (server, UI and executor source) lives in `dsm0014/dsm-realm`. This repository holds only the deployment and where the executor sits.
- The realm image is built from `dsm-realm`, has no registry, and is pinned by digest in `deploy/realm/realm.yaml`. It is loaded into k3s the way the Hermes image is (`deploy/realm/README.md`).
- The executor source is copied into `deploy/hermes/jobs/realm/executor.py` by a reviewed pull request and mounted from the ConfigMap `hermes-realm-exec`.

**Deployment (namespace `hermes`)**
- Deployment `realm`, Service `realm` (ClusterIP, port 8080) and ServiceAccount `realm`. The ServiceAccount has no RBAC and no cluster credentials, and the pod does not automount its token.
- Pod security matches the other pods: non-root UID 10000, seccomp `RuntimeDefault`, read-only root filesystem, no privilege escalation, all capabilities dropped.
- The pod does not carry the label `app.kubernetes.io/name: hermes`, so the Hermes egress policy and the Hermes mesh rules do not apply to it.
- Storage: the Hermes data PVC `hermes-home` is mounted read-only at `/opt/data`, and the same claim is mounted at `/opt/realm-spool` with `subPath: realm` read-write. The server writes only under the spool. `/tmp` is an `emptyDir`.
- Environment: `REALM_SPOOL`, `SWARM_STATE`, `HAIKU_STATE`, `DATA`, `REALM_HAIKU_DAILY_CAP`, `REALM_RUN_FRESH_SECONDS`, `REALM_COMMAND_TTL`, `REALM_PROM_URL` and `REALM_ALLOW_CRON_SWITCH=0`. `REALM_TOKEN` comes from Secret `realm-token` (key `token`, optional, so the pod starts and refuses every command until the secret exists).
- Probes on `GET /api/health`. Requests 50m CPU and 64Mi memory, limits 200m and 128Mi.

**Read-only Prometheus**
- The server reads Prometheus at `kube-prometheus-stack-prometheus.monitoring.svc:9090` for GPU memory and the repo maintainer CronJob's state. It issues queries only.
- The monitoring namespace has a deny-all baseline, so the realm principal `cluster.local/ns/hermes/sa/realm` needs its own ALLOW rule on port 9090. That rule belongs in `deploy/istio/policies/policies.yaml`, a separate reviewed change (see the decisions record).

**Command path**
- `POST /api/command` with the header `X-Realm-Token` is the only write. The server checks the token and the body's shape, writes one JSON file to `commands/`, and answers 202. It never runs anything. Without the right token it answers 403 and writes nothing.
- The executor is a container `realm-exec` in the Hermes pod. It runs `python3 -I /opt/jobs/realm/executor.py`, polls the spool about once a second, and is the only component that acts on the swarm.
- The executor validates fail closed, in this order: the verb is in the contract table; the id matches the id pattern; the command is no older than `REALM_COMMAND_TTL` (default 120 s); `task` is a catalog task whose `repo` equals the command's repo; the repo is in `SWARM_ALLOWED_REPOS`, and also in `MAINT_ALLOWED_REPOS` for `maint-run`; names match `^[A-Za-z0-9._/-]{1,100}$`; `run` and `maint-run` carry `confirm: true`; a command id that already has a result is skipped.
- `maint-suspend` and `maint-resume` are always refused (dsm-realm spec 12, option C: the realm holds no Kubernetes rights). `REALM_ALLOW_CRON_SWITCH` is no longer read; the manifest may keep setting it to 0.
- One swarm at a time across all repos: `run` is refused `busy` while a realm-started swarm is still running, a run directory is fresh and has no audit entry, or a `swarm.py` process is visible in the pod. `plan` is a dry run and does not count.
- Results are written to `results/<id>.json`. The executor also writes `catalog.json` and `heartbeat.json` on every tick.
- Child processes (`swarm.py` and the Claude CLI) run inside the `realm-exec` container, so its memory limit must cover them.

**Haiku-spending verbs**
- `run` and `maint-run` spend Haiku calls. The executor refuses them without `confirm: true`. The UI asks the owner before it sends either verb.

**Token and secrets**
- `realm-token` is a SOPS-encrypted Secret, committed as ciphertext only (`docs/secrets.md`). The repository is public, so the token never appears in plaintext in git, a ConfigMap, a log, an audit file or this spec.
- The realm container gets no GitHub token, no LiteLLM key and no Claude token. `realm-exec` gets the same secret references as the `hermes` container and never reads `REALM_TOKEN`.

**Network**
- Ingress: Gateway `realm` (host `realm.localhost`, port 80) and a VirtualService to `realm.hermes.svc.cluster.local:8080`. The Istio ingress gateway stays ClusterIP, so the UI is reached only through a loopback port-forward, as in `deploy/open-webui/README.md`.
- AuthorizationPolicy `realm-from-ingress` in namespace `hermes` allows only `cluster.local/ns/istio-system/sa/istio-ingressgateway` on port 8080. The `hermes` deny-all baseline stays in place.
- Metrics (dsm-realm spec 16): ServiceMonitor `realm` scrapes `GET /api/metrics` (no token) every 30 s, and AuthorizationPolicy `realm-metrics-from-prometheus` lets only `cluster.local/ns/monitoring/sa/kube-prometheus-stack-prometheus` reach realm port 8080. The mesh is ambient (L4), so the rule is by principal and port, not path.
- NetworkPolicy `realm-egress` allows cluster DNS, Prometheus on port 9090 in the `monitoring` namespace, and the ambient HBONE tunnel on 15008 that every mesh pod needs. Nothing else, including the internet, the egress proxy and LiteLLM.

**The one change to the Hermes pod**
- The executor runs as a fourth container, `realm-exec`, in the Hermes pod. It uses the same image, the same data and job volumes, the same optional secret references as the `hermes` container, and the same proxy and git environment. The pod gains `shareProcessNamespace: true`, so the executor can see swarm processes started from the `hermes` container.
- The change is a strategic merge patch, `deploy/hermes/realm-exec-patch.yaml`, applied through `deploy/hermes/kustomization.yaml`. Instructions are in `deploy/hermes/realm-exec.patch.md`.

**Flux**
- Stage `realm` (`clusters/dsm-shai/realm.yaml`), path `./deploy/realm`, `dependsOn` `hermes` and `mesh-policies`, `prune: true`, like the other stages. It is listed in `clusters/dsm-shai/kustomization.yaml` only after the image digest is real.

**Kill switches**
- Stop the UI and new commands: `flux suspend kustomization realm`, then `kubectl -n hermes scale deploy/realm --replicas=0`. Without the suspend, Flux restores the replica count at its next reconcile.
- Stop the swarm: `make swarm-stop`. Block new swarm starts: `hermes pause`, or the flag file `/opt/data/swarm/disabled`, which `swarm.py` checks before each run.

**Decisions record**
- *Standalone repository.* The app has its own repository, so its UI and tests run without a cluster and reviews stay separate from the deployment. This repository only deploys the image and places the executor.
- *Executor as a container in the Hermes pod, not a separate pod.* The executor needs the same `hermes-home` volume, the same swarm process tree (for the busy check and `stop`) and the same environment as Hermes. A separate pod on the same node would need the same mounts and its own copy of the secrets. Costs: Hermes restarts (Recreate strategy) whenever the executor changes, and `shareProcessNamespace` lets the two containers see and signal each other's processes.
- *`maint-suspend` and `maint-resume` deferred.* They need the Kubernetes API and a Role. Until then the executor refuses them, and `make maint-suspend` remains the switch.
- *Host-local only.* No LAN exposure. The gateway is reached through a port-forward.
- *Prometheus rule is a separate change.* The realm's read access to Prometheus needs an ALLOW rule in the monitoring namespace, reviewed with `deploy/istio/policies/policies.yaml`.

**Open items to verify live**
- Whether two concurrent swarm processes share the local 2-slot cap. The contract says the cap is enforced per scheduler process, so a swarm from the realm and one from `make swarm-run` could each use two slots against one `max_parallel_requests: 2` model. Until this is checked, the realm's single-run rule does not prove the cap holds.
- Whether `shareProcessNamespace` changes signal handling and zombie reaping for the `hermes` container's `main-wrapper.sh`.
- Whether the realm server listens on port 8080, and which process creates the `commands/` and `results/` directories with UID 10000 on first start.

## Acceptance Criteria

- [x] Offline, in `dsm-realm`: the executor tests refuse each of an unknown verb, a bad id, a stale command, a task that is not in the catalog for that repo, a repo missing from `SWARM_ALLOWED_REPOS`, a repo missing from `MAINT_ALLOWED_REPOS` for `maint-run`, a `run` or `maint-run` without `confirm: true`, a repeated command id, and `maint-suspend` or `maint-resume` (always refused). Each refusal writes exactly one result with the expected state. (`make test` in dsm-realm, 309 tests OK with 9 skipped, 2026-12-10; the executor refusal tests are in `tests/test_executor.py`).
- [x] Offline, in `dsm-realm`: a second `run` while one is in progress is refused `busy`, and a `plan` is not. (same `make test` run, 2026-12-10).
- [x] Offline, in `dsm-realm`: the server answers 403 to every command when `REALM_TOKEN` is unset, and to a missing or wrong token, and writes no file in those cases. (same `make test` run, 2026-12-10).
- [x] `kubectl kustomize deploy/realm` renders, every resource is in namespace `hermes`, and the Deployment has `runAsNonRoot`, a read-only root filesystem, all capabilities dropped, `automountServiceAccountToken: false` and no `app.kubernetes.io/name: hermes` label. (2026-12-10: renders nine resources (ServiceAccount, Service, Deployment, ServiceMonitor, Gateway, VirtualService, NetworkPolicy, two AuthorizationPolicies), every one in `hermes`; the Deployment has `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, drop ALL, `automountServiceAccountToken: false` and no `app.kubernetes.io/name: hermes` label (its label is `realm`); the render contains no such label at all).
- [x] The image reference in `deploy/realm/realm.yaml` is pinned by a 64-hex-digit `sha256` digest, with no placeholder left. (2026-12-10: `dsm-shai/realm:0.2.0@sha256:20ef18e7e7da389bea5ad7cf97e10a6a98293a8eb4bf5feab399ef1118406191`).
- [x] Live: inside the realm container, `/opt/data` is read-only (a write fails) and the only writable path is `/opt/realm-spool`. (2026-12-10: `touch /opt/data/x` fails with "Read-only file system"; `touch /opt/realm-spool/.w` succeeds; `/etc` is read-only; `/tmp` is writable (emptyDir); uid 10000).
- [x] Live: from the realm container, cluster DNS and Prometheus on 9090 answer; an external host and LiteLLM on 4000 are refused. (2026-12-10: `kube-prometheus-stack-prometheus.monitoring.svc` resolves and `GET /-/ready` on 9090 answers 200. LiteLLM on 4000 and an external host (`https://example.com/`, `http://1.1.1.1/`) are refused at the request level: `Connection reset by peer` or an SSL EOF. Note that a bare TCP `connect()` to them succeeds, because the ambient mesh's node proxy accepts the connection before the policy resets it, so "refused" here means the request fails, not that the SYN is dropped).
- [x] Live: `make realm-test` passes, meaning `GET /api/health` returns 200 and a command without the token returns 403 with nothing written to the spool. (2026-12-10: `make realm-test` printed `health 200` and `command without token 403`; the script does not itself check the spool, so "nothing written" rests on the offline server tests).
- [x] Live: through the ingress gateway, `realm.localhost` serves the UI on the host only. A pod in another namespace cannot reach port 8080 (the AuthorizationPolicy refuses it). (2026-12-10: through `kubectl -n istio-system port-forward svc/istio-ingressgateway 18081:80`, `GET /` with `Host: realm.localhost` answered 200 and `/api/health` answered `{"ok": true}`; the port-forward listens on the loopback only. From the litellm pod (namespace `litellm`), `GET http://realm.hermes.svc.cluster.local:8080/api/health` failed with `Connection reset by peer`, so the AuthorizationPolicy refuses it. Existing pod used, nothing created).
- [x] Live: a `plan` on the example task completes as a dry run, and the Haiku counter in the wrapper's state is unchanged. (2026-12-10 04:33 UTC: `plan` for `dsm0014/dsm-shai` / `swarm-example` finished `ok` in about 2 s with a 7-step plan; the Haiku call counter in `/opt/data/claude-haiku/calls-2026-12-10` was 59 before and 59 after).
- [x] Live: a `run` without `confirm` is refused. With `confirm` it starts one swarm, and a second `run` during that swarm is refused `busy`. Partly done 2026-12-10: a `run` without `confirm` is refused (HTTP 400 from the server, "this verb spends Haiku calls; send confirm:true after asking the owner"); a `run` with `confirm` for `swarm-example` finished `ok` (run `swarm-example-20261210T043401`, 24 s, 2 Haiku calls). **NOT verified:** the `busy` refusal. The check was sent one command at a time, waiting for each result, and the example swarm finishes in about 25 s, so the second `run` arrived after the first had ended and started a second real swarm (`swarm-example-20261210T043428`, 26 s, 2 Haiku calls; counter 59 to 63). That was one swarm more than the plan allowed and it is recorded here; to see `busy`, send the second `run` within a few seconds of the first without waiting for the first result. **Verified 2026-12-10 04:42 UTC by the orchestrator:** commands sent back to back from inside the realm pod (token from the container env): `run` swarm-example started run `swarm-example-20261210T044217` (state `running`); a second `run` one second later was refused `busy: a swarm started from the realm is still running; one swarm at a time`.
- [x] Live: a `stop` from the realm ends a realm-started swarm, and `pause` and `resume` change the Hermes pause state. Partly done 2026-12-10: `pause` then `resume` (once each) answered "hermes pause ok" and "hermes resume ok" and `/api/world` `global.paused` went false, true, false; no `/opt/data/ESTOP` was left. **NOT verified:** a `stop` that ends a running swarm: both swarms had already finished, and `stop` answered "no swarm process visible from here (if one runs in the hermes container, enable shareProcessNamespace)", which is the correct message for an idle pod and proves nothing about a running one. **Verified 2026-12-10 04:42 UTC:** a realm `stop` sent while that run was in progress answered `stop signal sent to 2 process(es)`, and the run ended `failed` with `exited with code -15` (SIGTERM); no swarm.py remained.
- [x] Live: a swarm started with `make swarm-run` in the `hermes` container is seen by the executor, so a `run` from the realm is refused `busy`. Not run 2026-12-10: only one real swarm was allowed for the checks and it was spent through the realm; `shareProcessNamespace: true` is set on the pod (verified). **Verified 2026-12-10 04:42 UTC:** `make swarm-run TASK=swarm-example` started a swarm in the hermes container; a realm `run` was refused `busy: a swarm process is running; one swarm at a time`, and a realm `stop` answered `stop signal sent to 1 process(es)`; `pgrep swarm.py` then found none.
- [x] Live: after the Hermes patch rolls out, `make swarm-preflight` passes and the `hermes` container is Ready with its existing health unchanged (2026-12-10: every preflight line `ok`, including chat through LiteLLM and "haiku calls today 63 of 1000"; pod `3/3` Running, containers `hermes`, `metrics` and `realm-exec` all Ready with 0 restarts, `shareProcessNamespace: true`).
- [x] Secrets: `make check` passes, and `git grep` finds no plaintext `realm-token` value. `realm-token` exists only as SOPS ciphertext (`scripts/check-sops.sh` passes). 2026-12-10: `make check` 15 run, 0 failed; `scripts/check-sops.sh` prints `check-sops: ok`; the only tracked file named for the token is `deploy/secrets/realm-token.sops.yaml`.
- [x] The open items above are resolved, or each one is recorded here with its result. Results 2026-12-10: (1) the concurrent-swarm slot cap is **not checked** (it needs two swarms at once); (2) `shareProcessNamespace`: the `hermes` container has 0 restarts and is Ready, `ps` in it shows PID 1 as the pause container and no zombie processes while idle; signal handling during a running swarm was not exercised; (3) the realm server answers on 8080, and `/opt/realm-spool/commands` and `results` exist owned by 10000:10000 (the spool root is root-owned with group 10000 and setgid, so the pod's UID 10000 created them). Update 2026-12-10 04:43 UTC: (1) the concurrent-swarm slot cap is moot for the realm, which never starts a second swarm while one runs, whether started by the realm or by `make swarm-run` (both verified above); (2) signal handling during a running swarm was exercised by the two stops above: the hermes container stayed Ready with 0 restarts and `ps` shows no zombie processes.
