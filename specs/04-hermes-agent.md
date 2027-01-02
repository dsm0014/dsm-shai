# Spec 04 — Hermes Agent

**Status:** PARTIAL (running; the LiteLLM MCP gateway and browser tools are out of scope; the acceptance boxes below still need ticking against deploy/hermes/README.md)

> **Egress, current state (specs 11, 12 and 15):** the pod has no direct internet route. Everything leaves through the Squid forward proxy in namespace `egress-proxy`. Port 3128 (the pod-wide default, `HTTPS_PROXY`) tunnels HTTPS only to the five GitHub hosts, `api.anthropic.com` and the Discord hosts. Port 3129 tunnels HTTPS to any public host and is used only by `claude-haiku.sh` in research mode (spec 15). The pod holds an optional `GITHUB_TOKEN`. There are no cluster credentials.

> **Removed 2027-01-01** (spec 28 step 2): the swarm named in the next line.
>
> **Pointer (spec 13):** swarm orchestration (Haiku plus local Qwen workers, scheduled jobs) lives in spec 13; Hermes runs it from `/opt/jobs/swarm`.

## Purpose
Run Hermes Agent (NousResearch/hermes-agent, MIT) in the k3s namespace `hermes`, using in-cluster Ollama (via the LiteLLM gateway, spec 09) for inference and OpenViking as persistent memory, knowledge and skills storage. Hermes runs under tight autonomy boundaries so it can safely write reusable skills from completed tasks. Depends on spec 01 (cluster), spec 02 (inference), spec 03 (OpenViking), spec 08 (Istio mesh and egress control) and spec 09 (LiteLLM gateway).

## Behavior

**Image**
- The image is built from a Dockerfile in `deploy/hermes/`. The Hermes version is pinned through a build arg (release tag or commit SHA), and the base image is pinned by tag or digest.
- The upstream install script (`install.sh`) may be run only at build time, against the pinned version. Nothing is fetched with `curl | bash` at container start.
- The image runs as a non-root UID/GID, and that user owns `~/.hermes` and the workspace.
- The image is imported into k3s (`k3s ctr images import` or a local registry), and the Deployment uses `imagePullPolicy: IfNotPresent`.

**Configuration**
- `config.yaml` is delivered by a ConfigMap. An init container or entrypoint copies it into `~/.hermes/config.yaml` on each start, so the ConfigMap stays the source of truth.
- The model provider is a custom OpenAI-compatible endpoint with base URL `http://litellm.litellm.svc:4000/v1` and model alias `chat` (`qwen3.5:9b` since 2026-11-16, see the amendments). Authentication uses the `hermes` LiteLLM virtual key (spec 09), delivered as a SOPS-managed Secret (spec 07).
- **Amendment (2026-11-16):** the Hermes context length is 65536, matching `OLLAMA_CONTEXT_LENGTH` (raised in spec 02). Hermes refuses any local model below 64K, so the chat model was `llama3.1:8b` (spec 02 amendment). The ConfigMap comments name that coupling, so a change to one is made to the other.
- **Amendment (2026-11-16, later):** the chat model is `qwen3.5:9b` with `agent.reasoning_effort: medium` (thinking must stay on) and `agent.coding_context: off`. `llama3.1:8b` scored 21/40 on a replay of Hermes's real request because its Ollama template forces a tool call every turn; `qwen3.5:9b` scores 40/40 (`deploy/hermes/README.md`). The container also runs with `readOnlyRootFilesystem` and a `/tmp` emptyDir.
- **Amendment (2026-12-31):** the chat model is Qwen 3.8 27B with `agent.reasoning_effort: medium` (spec 02 amendment of the same date).
- OpenViking (`http://openviking.openviking.svc`) is configured as the memory, knowledge and skills backend. It is wired through MCP via the LiteLLM MCP gateway (spec 09) if Hermes supports it, and through the closest supported integration (HTTP tool or skill) otherwise. The chosen path is documented in `deploy/hermes/README.md`.
- **Note (direct OpenViking access):** Hermes reaches OpenViking directly over HTTP at `http://openviking.openviking.svc`, not through the LiteLLM MCP gateway. The reason is that the 9B model (`qwen3.5:9b`) has a tool-surface problem, so the gateway's tool surface is kept out of its path. The direct route is the one allowed in the egress rules below.

**Storage**
- `~/.hermes` lives on a PVC on the WSL ext4 volume (local-path StorageClass, not `/mnt/c`). It holds config, sessions and locally generated skills, and survives pod restarts and image upgrades.
- A separate bounded workspace volume (PVC or `emptyDir` with `sizeLimit`, e.g. 10Gi) is the agent's working directory.
- There are no `hostPath` mounts and no access to the Docker or containerd socket.

**Safety boundaries**
- The pod runs as non-root with `runAsNonRoot`, `allowPrivilegeEscalation: false`, all capabilities dropped, `seccompProfile: RuntimeDefault`, and a read-only root filesystem where feasible. Writable paths are only `~/.hermes`, the workspace and `/tmp`.
- A dedicated ServiceAccount is used with `automountServiceAccountToken: false` and no RoleBindings. The pod has no cluster-admin credentials.
- Access is controlled by Istio (spec 08), with a baseline default-deny NetworkPolicy for ingress and egress. Egress is allowed only to the following:
  - LiteLLM in namespace `litellm` on 4000 (Hermes has no direct route to Ollama).
  - OpenViking in namespace `openviking` on its service port.
  - kube-dns on 53 UDP/TCP.
  - The Squid egress proxy on 3128 (restricted hostname allowlist) and 3129 (open web, Haiku research only), plus the ambient HBONE tunnel on 15008. The allowlist is `deploy/istio/egress/squid.conf`.
- The hostname allowlist is enforced by the Squid proxy (`deploy/istio/egress/`), not by `REGISTRY_ONLY` (ambient ztunnel does not enforce it, spec 08). The NetworkPolicy blocks every direct route, so the proxy is the only way out.
- CPU and memory requests and limits are set on the container (e.g. 500m/2Gi requests, 2 CPU/4Gi limits). The workspace is size-bounded.

**Operation**
- Interactive mode: `kubectl -n hermes exec -it deploy/hermes -- hermes` (or `attach`) opens a session with the persisted config.
- Headless mode: the Deployment (one replica, `Recreate` strategy) runs Hermes as a long-lived process that survives disconnects. Its logs are readable via `kubectl logs`. The pod restarts on failure and resumes with state from `~/.hermes`.
- A readiness and liveness check confirms the process is alive and that LiteLLM and OpenViking are reachable.

## Acceptance Criteria
- [ ] The image builds from the repo with a pinned Hermes version, and no network fetch of install scripts occurs at runtime.
- [ ] Pod `hermes` is Running in namespace `hermes`, with `~/.hermes` on a PVC backed by the WSL ext4 volume.
- [ ] `~/.hermes/config.yaml` matches the ConfigMap and shows the LiteLLM `/v1` URL, the `chat` alias and context length 65536.
- [ ] Deleting the pod preserves `~/.hermes` contents (sessions, skills) after the replacement starts.
- [ ] `kubectl auth can-i --list` from inside the pod shows no cluster permissions, and no token exists at `/var/run/secrets/kubernetes.io`.
- [ ] The container runs as a non-root user with no extra capabilities and no `hostPath` volumes, and resource limits are set.
- [ ] From the pod, LiteLLM, OpenViking and an allowlisted web host (reached through the Squid proxy's restricted listener on 3128) are reachable. Ollama directly, an arbitrary non-allowlisted host and the Kubernetes API are not.
- [ ] An interactive session via `kubectl exec -it` responds using `chat` (`qwen3.5:9b`, thinking on) via LiteLLM.
- [ ] Headless mode keeps running after the exec session disconnects, and `kubectl logs` shows activity.
- [ ] End-to-end check: a prompt such as "create a file in the workspace listing the 3 largest files in it, then summarize" makes Hermes call a tool and produce the file in the bounded workspace.
- [ ] After that task, a memory, knowledge or skill item is present in OpenViking. This is confirmed by querying the OpenViking API or CLI from outside the Hermes pod and finding an item attributable to the task.
- [ ] A second session retrieves that item from OpenViking, showing persistence beyond the first session's context.
- [ ] `deploy/hermes/README.md` documents the build, pin-bump, deploy, OpenViking integration path, web-allowlist mechanism, and how to drive the agent.
