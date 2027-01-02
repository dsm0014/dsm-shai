# deploy/

Declarative manifests for the dsm-shai stack. One directory per concern; each is a Kustomize root that a Flux `Kustomization` (spec 10) can point at directly. No secrets are committed (public repo): ciphertext only, see spec 07.

| Directory | Contents | Spec |
|---|---|---|
| `platform/` | namespaces, `RuntimeClass nvidia`, NVIDIA device plugin, smoke tests | 01 |
| `secrets/` | every Secret, as SOPS ciphertext (`docs/secrets.md`) | 07 |
| `network/` | who may call whom, as network policies | 28 |
| `istio/` | the mesh, its policies, the ingress gateway; `istio/egress/` is the Squid proxy | 08, 11 |
| `llamacpp/` | the local models: chat on the GPU, embeddings on the CPU | 25 |
| `ollama/` | the old model server, scaled to zero; to be removed | 02 |
| `litellm/` | the old model gateway, with Postgres; nothing calls it, to be removed | 09 |
| `openviking/` | agent memory, and the relay for Claude Code | 03, 24 |
| `hermes/` | the live Hermes 0.23.1, the repo maintainer, the Haiku wrapper | 04, 12, 16 |
| `hermes-next/` | Hermes 1.1.3 twice: a private chat and delegated tasks | 26 |
| `realm/` | the realm page | 17 |
| `monitoring/` | Prometheus, Grafana, Alertmanager, the GPU exporter | 06, 23 |
| `ops/` | the canary of the monthly fire drill | 27 |
| `claude-code/` | the memory plugin that Claude Code on the PC installs; not applied to the cluster | 24 |
| `flux/` | documentation only; the stages are in `clusters/dsm-shai/` | 10 |

Each directory has its own README.

## Bootstrap order

1. **Windows config, from WSL**: copy `windows/wslconfig.example` to the Windows profile's `.wslconfig`, e.g. `cp windows/wslconfig.example /mnt/c/Users/<you>/.wslconfig` (step 2 does this if the file is absent). Note that `~/.wslconfig` is the WSL home, which WSL does not read; the file must live in the Windows profile, whose WSL path is `$(wslpath "$(cmd.exe /c 'echo %UserProfile%' 2>/dev/null | tr -d '\r')")`. Keep the Windows NVIDIA driver current; do not install a Linux display driver in WSL.
2. **Host** (WSL, Debian/Ubuntu): `sudo scripts/install-all.sh`. It enables systemd in `/etc/wsl.conf`, installs the pinned tools (`kubectl`, `helm`, `flux`, `nvidia-ctk`; versions in `scripts/versions.env`), and installs and configures k3s. If it reports that `.wslconfig` or `/etc/wsl.conf` changed, run `wsl --shutdown` from Windows, restart WSL, and re-run it. Verify fails the RAM check until that restart happens (`free -m` must show at least 23,552 MB).
3. **Cluster contents**: `sudo scripts/install-all.sh` runs `scripts/25-platform.sh` until Flux is installed. It applies `deploy/platform/namespaces.yaml` and `runtimeclass-nvidia.yaml` and installs the NVIDIA device plugin with Helm (chart version from `scripts/versions.env`, values mirroring `deploy/platform/nvidia-device-plugin/helmrelease.yaml`), then waits for the node to advertise `nvidia.com/gpu: 1`. It can also be run alone. Then run `scripts/bootstrap-flux.sh`: Flux adopts the Helm release and applies everything else in order (`deploy/flux/README.md`), and from then on `25-platform.sh` skips itself. Flux needs the age key to decrypt the Secrets, so restore that first (`docs/restore.md`).
4. **Images that no registry has**: build and load them with `scripts/build-hermes-image.sh`, `scripts/build-hermes-next-image.sh` and `scripts/load-realm-image.sh`. Until then those pods wait.
5. **Host services and timers**: `scripts/systemd/README.md`.
6. **Verify**: `scripts/30-verify.sh` (add `--idempotent` to also confirm that re-running the install scripts changes nothing).

Scripts are safe to re-run: every step checks current state first and prints `CHANGED: ...` only when it modifies something.

## Notes

- k3s runs with Traefik disabled (`/etc/rancher/k3s/config.yaml`); the Istio ingress gateway (spec 08) is the single entry point. servicelb stays at its default.
- The `nvidia` runtime is registered by k3s auto-detecting `nvidia-container-runtime` when it starts, not by running `nvidia-ctk runtime configure` against the generated containerd config (k3s regenerates it). `scripts/20-k3s.sh` restarts k3s once if the runtime is missing from that config.
- The default `local-path` StorageClass and its data directory (`/var/lib/rancher/k3s/storage`) come from k3s and live on the WSL ext4 volume. Do not point storage at `/mnt/c`.
- If pods cannot resolve DNS on WSL2, re-run with `K3S_RESOLV_CONF=<path to a resolv.conf with real nameservers> sudo -E scripts/20-k3s.sh`.
- Namespaces carry `kustomize.toolkit.fluxcd.io/prune: disabled` so Flux never deletes a namespace and its PVCs.
- `platform/tests/` is deliberately outside the `platform/` Kustomization; `scripts/30-verify.sh` applies and removes it.

## Teardown and rollback

- **Remove one workload**: delete its file in `clusters/dsm-shai/` and its line in the kustomization there, in a pull request. Flux removes the pods. Namespaces and the volumes that hold data carry `kustomize.toolkit.fluxcd.io/prune: disabled` and stay; deleting them is a separate step that loses the data.
- **Roll back a bad change**: `git revert` the commit and let Flux reconcile (or `kubectl apply -k` / `helm rollback` before Flux exists). Tag `v1.0.0` is the full stack before the removals of spec 28.
- **Remove the cluster**: `sudo /usr/local/bin/k3s-uninstall.sh` (deletes all cluster state, including local-path volumes). Re-create it with `sudo scripts/install-all.sh`.
- **Revert host tooling**: remove `/usr/local/bin/{kubectl,helm,flux}`; `sudo apt-mark unhold nvidia-container-toolkit nvidia-container-toolkit-base libnvidia-container-tools libnvidia-container1 && sudo apt-get remove nvidia-container-toolkit`.
