# GitOps with Flux (spec 10)

Flux 2.10.0 (pinned components, `clusters/dsm-shai/flux-system/gotk-components.yaml`) reconciles `main` of this public repository. Only the source, kustomize and helm controllers are installed. Bootstrap is idempotent: `scripts/bootstrap-flux.sh`.

## Stages

Each stage is a Flux `Kustomization` in `clusters/dsm-shai/`. A stage applies only after the stages it depends on are Ready.

| Stage | Path | Depends on |
|---|---|---|
| `platform` | `deploy/platform` | none |
| `secrets` | `deploy/secrets` (decrypted in-cluster with `sops-age`) | platform |
| `network` | `deploy/network` | platform |
| `monitoring` | `deploy/monitoring` | secrets |
| `istio` | `deploy/istio` | monitoring |
| `inference` | `deploy/ollama` | istio |
| `llamacpp` | `deploy/llamacpp` | inference, istio |
| `egress` | `deploy/istio/egress` (Squid) | platform, istio |
| `ops` | `deploy/ops` (the canary) | platform, istio |
| `litellm` | `deploy/litellm` | inference, istio |
| `openviking` | `deploy/openviking` | llamacpp, secrets |
| `mesh-policies` | `deploy/istio/policies` | istio, litellm, openviking, inference |
| `hermes` | `deploy/hermes` | llamacpp, openviking, secrets, egress |
| `hermes-next` | `deploy/hermes-next` | hermes, llamacpp, openviking, secrets, egress, mesh-policies |
| `realm` | `deploy/realm` | hermes, mesh-policies |
| `monitoring-extras` | `deploy/monitoring/extras` | monitoring, istio |
| `gpu-exporter` | `deploy/monitoring/gpu-exporter` | monitoring, platform |

That is 17 stages, plus `flux-system`, which applies this list. What runs on the PC outside the cluster (backup, watchdog, audits) is not managed by Flux; see `scripts/systemd/README.md`.

## Secrets

SOPS with age (`.sops.yaml`, `encrypted_regex: ^(data|stringData)$`). The decryption key is the `sops-age` Secret in `flux-system`. Workflow in `docs/secrets.md`. Break-glass apply in `scripts/apply-secrets.sh`.

## Secret scanning (before commit and in CI)

- `.pre-commit-config.yaml`: gitleaks (v8.21.2) and `scripts/check-sops.sh`.
- `ci/secret-scan.workflow.yml`: gitleaks action and `scripts/check-sops.sh` on every push and pull request. **Not active yet:** GitHub refused to create the workflow with the current `gh` token (it lacks the `workflow` scope). To activate it, run `mkdir -p .github/workflows && cp ci/secret-scan.workflow.yml .github/workflows/secret-scan.yml`, then push with a token that has the `workflow` scope.
- `scripts/check-sops.sh`: every tracked `*.sops.yaml` (except the `.sops.yaml` config) must have a `sops:` block and `ENC[AES256_GCM` ciphertext. Tracked files must not contain LiteLLM, OpenViking or age private-key patterns. Verified: passes on the current tree, and a planted key fails the check.

## Tests (2026-11-16)

| Test | Result |
|---|---|
| `flux suspend` / `resume` on the `istio` stage | suspended state shown; resumed and reapplied the same revision (`main@0271961c`) |
| Controller memory (`kubectl top`) | helm 59 Mi, kustomize 107 Mi, source 82 Mi (limit 512 Mi each) |
| Deliberate break: a bad value blocks the dependent stage | **done** on a throwaway branch and separate test Kustomizations (`breaktest-a` to `breaktest-b`, `dependsOn`): `breaktest-a` failed its dry-run (`.spec.replicas` expected numeric), `breaktest-b` reported `DependencyNotReady` |
| `git revert` rollback | **done** on the same throwaway branch: reverting the break commit, then reconcile, returned both stages to Ready and applied the downstream object. Test objects and the branch were removed afterwards |
| Egress REGISTRY_ONLY for Flux | **n/a**: Flux's own egress is handled by the NetworkPolicies in `flux-system` (`allow-egress`, `allow-scraping`, `allow-webhooks`) |

## Flux's own network policies

`flux-system` already has three NetworkPolicies (`allow-egress`, `allow-scraping`, `allow-webhooks`). They are not changed here. The other namespaces are covered by `deploy/network`.

## Operating

```sh
flux get kustomizations                 # all stages
flux reconcile kustomization <name>     # force a stage
flux suspend kustomization <name>; flux resume kustomization <name>   # pause a stage during manual work
```
