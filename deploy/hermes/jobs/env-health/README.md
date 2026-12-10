# env-health: the two-hourly environment check

A Kubernetes CronJob (`deploy/hermes/envhealth-cronjob.yaml`, schedule `17 */2 * * *`) runs `envhealth.py` in the Hermes image.
It checks the environment, writes one JSON line per pass, opens one PR per warning, and merges only the PRs the gate allows.
No LLM is involved: every decision is a plain function in `envhealth.py` with unit tests in `tests/`.

## Pass

```mermaid
flowchart TD
    A[Kill switch set?] -->|yes| S[audit: skipped, exit 0]
    A -->|no| C[Collect: Flux, hermes pods, realm, LiteLLM, OpenViking, Squid CONNECT, maintainer and repo-work audit logs, pods and Jobs in 8 namespaces]
    C --> E[evaluate: findings ok, warn or unknown]
    E --> P[plan: one PR per warn; skip if a PR is open, in cooldown, or over the per-pass cap]
    P --> F[For each PR: run the fix class if enabled, then open branch, docs/health file and PR]
    F --> M[merge_one: at most one merge, only if merge_blockers is empty]
    M --> L[audit line, last-summary.txt, summary.log]
```

Checks (keys used in finding titles):

| Key | Check | Warn when | Fix class |
|---|---|---|---|
| `flux` | Flux kustomizations Ready | any not Ready | none (report) |
| `hermes` | a Ready hermes pod | none Ready | none |
| `realm`, `litellm`, `openviking` | `/api/health`, `/health/liveliness`, `/health` | not 200 | none |
| `squid` | CONNECT api.github.com:443 through squid.egress-proxy.svc:3128 | not `200` | delete the squid pod (Deployment recreates it), then re-check |
| `maintainer` | newest run in `/opt/data/maintainer/audit.jsonl` | failed, or no run for 2 h | none |
| `repo-work` | last 5 `repo_work` runs in `/opt/data/swarm/audit.jsonl` | 4 or more failed | none |
| `pods-<ns>` | pods not Running or Completed, per namespace | any | delete Error pods owned by a Job of a CronJob whose newest Job succeeded, older than `failedJobsHistoryLimit` |
| `mesh` | ztunnel enrolment | never checked (see below) | would delete unenrolled pods |

## Kill switches

| Path | Effect |
|---|---|
| `/opt/data/ESTOP` | the whole pass stops before any action (shared with Hermes) |
| `/opt/data/envhealth/disabled` | the same, for this job only |
| `/opt/data/envhealth/no-merge` | checks and PRs run; nothing is merged |
| `ENVHEALTH_CLUSTER_FIXES` (CronJob env, default `0`) | cluster fixes are reported as blocked, not run |

To pause: `touch /opt/data/envhealth/disabled` (or suspend the CronJob in a reviewed change). To resume: remove the file.

## Merge gate (`merge_blockers`)

The cron merges a PR only when every rule holds; the first failing rule keeps the PR open:

1. No `no-merge` switch and no `ESTOP` (`ESTOP` already stops the pass).
2. The PR is open, not a draft, targets `main`, has a head branch starting `env-health/`, and a title starting `env-health: `.
3. The PR has at least one changed file, every file is `added` or `modified` (no delete, no rename from a non-allowed path).
4. Every changed path is on the allowlist and on no denylist entry (`path_allowed`):
   - allowed: `docs/health/*.md`, `deploy/hermes/jobs/<job>/tests/**`, `scripts/check-*.py|sh`;
   - always refused: anything else under `deploy/` (manifests, RBAC, NetworkPolicy, mesh policy, Flux), `clusters/`, `.github/`, `ci/`, and any path containing `secret`, `rbac`, `networkpolicy`, `polic`, `kustomiz`, `flux`, `sops` or ending in `.env`.
5. The head commit has at least one check run, none pending, and every completed run concluded `success`, `neutral` or `skipped`. A 403 on the check-runs API counts as failing.
6. At most 1 merge per pass and 6 per UTC day (counted in `state.json`).

The merge itself is a squash merge, guarded by the head SHA read at the gate (a moved head is refused).

## Idempotence and limits

- One open PR per finding: PR titles are `env-health: <key>`; a finding with an open PR is skipped.
- Cooldown of 6 hours per finding after a PR is opened.
- At most 3 PRs opened per pass; the pass polls check runs for at most 1200 s; the script stops at `ENVHEALTH_WALL_SECONDS` (3600) and the CronJob has `activeDeadlineSeconds: 7500`, `backoffLimit: 0`, `concurrencyPolicy: Forbid`.
- Unreachable collectors yield `unknown`, never `warn`, so an outage of the check itself does not open PRs.

## RBAC (read-only)

ServiceAccount `hermes/env-health`. Flux stage `envhealth-rbac` (`deploy/envhealth-rbac/`) creates one Role `env-health-read` and RoleBinding per namespace in `hermes, ollama, openviking, litellm, egress-proxy, istio-system, monitoring, flux-system`:

- `pods`, `jobs` and `cronjobs` (batch): `get`, `list`, `watch`;
- `kustomizations` (kustomize.toolkit.fluxcd.io): `get`, `list`, `watch`, in `flux-system` only.

No secrets, no write verbs, no delete. Cluster fixes therefore cannot run until the owner decides otherwise (below).

## Network and mesh

- `envhealth-apiserver-egress` (NetworkPolicy, `hermes`): the pod reaches the Kubernetes Service (10.43.0.1:443) and the k3s server port 6443.
- Squid, LiteLLM, OpenViking and realm allow `cluster.local/ns/hermes/sa/env-health` (`deploy/istio/egress/policies.yaml`, `deploy/istio/policies/policies.yaml`). The realm rule is new and L4 only.

## Owner decisions (not made by this change)

- Whether to grant `delete` on pods (a separate Role) and set `ENVHEALTH_CLUSTER_FIXES=1`. Without it the squid, failed-Job and mesh fixes are reported as blocked.
- Mesh enrolment check: needs `get` on `pods/log` in `istio-system`, which is not granted. Until then `mesh` is `unknown`.
- The API egress rule uses 0.0.0.0/0 on port 6443; narrow it to the node IP.
- Required checks: the gate uses the check runs on the head commit (secret-scan today), not the branch-protection list.

## Tests

```
bash deploy/hermes/jobs/env-health/tests/run_tests.sh
```

Offline, standard library only. `test_gate.py` covers the allowlist and every gate rule; `test_decide.py` covers the parsers, the findings, the plan (open PR, cooldown, cap, unknown open-PR list) and the failed-Job target selection.
