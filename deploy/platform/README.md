# deploy/platform

Cluster foundation delivered first by Flux (spec 10, `platform` stage): the namespaces (`llamacpp`, `openviking`, `hermes`, `monitoring`, `egress-proxy`, `ops`, `nvidia-device-plugin`, and `open-webui`, `litellm` and `ollama`, which are empty but for a volume each, kept until 2027-01-31), `RuntimeClass nvidia`, and the NVIDIA device plugin as a pinned `HelmRelease`.

Flux never deletes a namespace (`prune: disabled`), because that would delete its volumes. `istio-system` is not in the list any more, but it still exists in the cluster, empty but for the old certificates.

The device plugin runs with `runtimeClassName: nvidia` and `affinity: null` (the chart's default affinity needs NFD labels that do not exist here). GPU pods must set `runtimeClassName: nvidia` and request `nvidia.com/gpu: 1`.

The default `local-path` StorageClass is provided by k3s and is not redeclared here.

`tests/` holds the GPU and PVC smoke tests used by `scripts/30-verify.sh`; it is not part of this Kustomization.
