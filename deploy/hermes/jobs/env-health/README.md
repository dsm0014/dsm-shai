# env-health: the two-hourly environment check

A Kubernetes CronJob (`deploy/hermes/envhealth-cronjob.yaml`, schedule `17 */2 * * *`) runs `envhealth.py` in the Hermes image.

- **Something is broken:** it opens one PR per root cause. The PR holds a manifest change, and merging it applies the fix through Flux.
- **Everything is healthy:** it opens nothing, and closes its own open PRs.

It never merges and never changes the cluster. The owner reviews and merges every fix.

## Pass

```mermaid
flowchart TD
    A[Kill switch set?] -->|yes| S[audit: skipped, exit 0]
    A -->|no| C[Collect and find problems]
    C -->|none| X[Close open env-health PRs whose cause is gone]
    C -->|some| W[Wait 10 minutes, look again]
    W -->|gone| X
    W -->|still there| G[Group problems by root cause]
    G --> F[Fixed rule, or Haiku when on: a manifest change]
    F -->|change found| P[Open one PR per cause]
    F -->|no change would help| N[Diagnosis in the summary and audit log, no PR]
    P --> X
    N --> X
```

## What counts as broken

| Kind | Broken when |
|---|---|
| `flux` | a kustomization is not Ready. One that only waits for a dependency or a health check is a symptom if anything else is wrong |
| `hermes` | no Ready hermes pod |
| `http` | realm `/api/health`, LiteLLM `/health/liveliness` or OpenViking `/health` is not 200 |
| `squid` | CONNECT api.github.com:443 through squid does not return 200 |
| `maintainer`, `repo-work` | the newest maintainer run failed or is over 2 h old; 4 of the last 5 repo-work runs failed |
| `pod`, `image` | a pod is waiting (crash loop, image pull), pending or not ready |
| `cronjob` | the newest finished run of a CronJob failed |

Not broken, so never a PR:
- **Failed pods left over from an earlier problem.** Their controller has already replaced them or finished the run.
- **An older failed run** of a CronJob whose newest run succeeded.
- **`openviking-extraction-watch`** (`ADVISORY_CRONJOBS`): it counts failures over the last 24 hours, so it stays red long after a repair. It is written to the summary as a note.
- **A check that could not run** (`UNKNOWN`). While there is one, no PR is closed either.

## Causes and fixes

| Cause | Recognised by | Suggested change |
|---|---|---|
| `mesh-gap` | ztunnel restarted inside its pod, and there are connection errors, or crash loops in pods older than that restart. Takes in every other problem except image pulls | restart annotation on `istio-cni` and `ztunnel` in `deploy/istio/helmreleases.yaml`; the new pods enrol everything again |
| `squid` | the CONNECT check fails | restart annotation on the squid Deployment |
| `image-pull-<namespace>` | ImagePullBackOff and similar | from Haiku, when on |
| anything else | the first problem names the cause | from Haiku, when on |

A restart is a manifest change too: the pod template gets `dsm-shai/restarted-at: "<time>"`, so Flux rolls the pods and does not revert it.

### Haiku suggestions (off)

Off because `CLAUDE.md` allows Haiku calls from the Hermes pod only. Turning them on is an owner decision: mount the
`hermes-claude-haiku` ConfigMap at `/opt/jobs/claude-haiku` and add the `hermes-claude` token, as in `maintainer-cronjob.yaml`.
Until then these causes get no PR; the summary and the audit log name them.

When on, Haiku (`claude-haiku.sh`: subscription, no tools, shared daily call cap) sees the problem messages and the editable manifests of the
affected namespaces. The PR says that Haiku wrote the change and that nothing has tested it. `check_edits` refuses an answer unless:

- it has 1 to 4 edits, and each replaces text that occurs exactly once in a file Haiku was shown;
- every file is a `.yaml` under `deploy/`, and the path does not contain secret, rbac, polic, namespace, sops, flux or kustomiz;
- no edit touches secrets, roles, policies, privileges, host access or the YAML document structure.

If no manifest change would help, there is no PR. The diagnosis is in `last-summary.txt` and `audit.jsonl`.

## Limits

- One open PR per cause; a cause that was handled is left alone for 6 hours; at most 3 PRs per pass.
- PRs are recognised by the branch `env-health/<cause>-<yyyymmddhhmm>` in this repository and the title prefix. Nothing else is ever closed.
- Closing also deletes the branch, unless commits were added to it.
- The script stops at `ENVHEALTH_WALL_SECONDS` (3600). `ENVHEALTH_RECHECK_SECONDS` (600) is the wait before the second look.

## State and kill switches

State is in `/opt/data/envhealth`: `audit.jsonl` (one line per pass), `last-summary.txt`, `summary.log`, `state.json`.

| Path | Effect |
|---|---|
| `/opt/data/ESTOP` | the pass stops before any action (shared with Hermes) |
| `/opt/data/envhealth/disabled` | the same, for this job only |

`run.sh --dry-run` looks once, prints what it would do and writes nothing to GitHub.

## Permissions

ServiceAccount `hermes/env-health`. Flux stage `envhealth-rbac` (`deploy/envhealth-rbac/`) grants `get`, `list` and `watch` on pods, jobs
and cronjobs in eight namespaces, and on kustomizations in `flux-system`. No secrets, no pod logs, no write verbs.

The pod gets the GitHub token (branches and PRs).

- `envhealth-apiserver-egress` (NetworkPolicy, `hermes`): the pod reaches the Kubernetes Service (10.43.0.1:443) and the k3s server port 6443.
  The rule uses 0.0.0.0/0 on port 6443; narrowing it to the node IP is an owner decision.
- Squid, LiteLLM, OpenViking and realm allow `cluster.local/ns/hermes/sa/env-health` (`deploy/istio/egress/policies.yaml`,
  `deploy/istio/policies/policies.yaml`).

Known limit: without pod logs, the cause of a crash loop is inferred from the pod status. When Hermes egress, GitHub or the cluster itself is
down, this job cannot open a PR; the host timer (`scripts/swarm-health.sh`) still reports.

## Tests

```
bash deploy/hermes/jobs/env-health/tests/run_tests.sh
```

Offline, standard library only. `test_decide.py` covers what counts as broken, the causes (including the outage of 2026-12-22) and the plan.
`test_fix.py` covers the restart annotations against the real manifests, the limits on Haiku's edits, and whole passes against a fake GitHub.
