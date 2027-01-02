# deploy/llamacpp

Two llama.cpp servers that can replace Ollama and LiteLLM (spec 25). **Not deployed: no Flux stage points here**, so this folder uses no GPU and no memory until the switch-over below.

| Server | Address | Runs on |
|---|---|---|
| `chat` | `http://chat.llamacpp.svc:8080/v1` | the GPU; unloads after 5 idle minutes |
| `embed` | `http://embed.llamacpp.svc:8080/v1` | the CPU, always loaded, about 600 MB |

- **Model and settings:** `model.args`. It is Qwen 3.8 27B, the same file that Ollama serves now. Why: `specs/25-model-trial.md`.
- **Model files** are in `/home/dsm0014/models` on the PC, mounted read-only. `scripts/fetch-models.sh` downloads them at a pinned revision and checks the SHA-256. The servers download nothing and have no network access out.
- **Free the GPU for a game:** `scripts/gpu.sh off`, then `on`. The start script waits while `~/models/gpu-off` exists.
- **Any model name works.** The server answers to every name, so callers keep `chat` and `embed`.
- **Stored memories stay valid.** The same embedding file gives the same vectors: lowest cosine similarity 0.99999 over 162 texts (`scripts/compare-embeddings.py OLD_URL NEW_URL` repeats the check).

## Limits that differ from Ollama

- **Long texts for embedding.** The embedding model was made for 2048 tokens. Ollama cuts a longer text without saying so. llama.cpp refuses it with HTTP 400, which would lose a memory, so `embed` raises the limit to 8192. The vector of a long text then differs from Ollama's, so OpenViking must cut at about the same place (step 3).
- **One request at a time**, as with Ollama. More requests wait.
- **The GPU is not shared.** Kubernetes has one GPU to give, and Ollama holds it. `chat` stays Pending until Ollama is gone.

## Switch over

These change together, in one pull request. Ollama must leave the GPU in the same change.

1. `scripts/fetch-models.sh` (chat model and embedding model, 11 GB).
2. **Flux:** a stage `llamacpp` for this folder. `hermes`, `hermes-next`, `openviking` and `mesh-policies` depend on it in place of `litellm`. Remove the stages `inference` and `litellm`; keep the volumes (spec 28).
3. **OpenViking**, `deploy/openviking/ov.conf`:
   - `embedding.dense.api_base` to the `embed` address and `vlm.api_base` to the `chat` address.
   - Add `"max_input_tokens": 1024` to `embedding` (about 4096 characters).
   - **Keep** provider `openai`, model `embed` and dimension 768. OpenViking records them with the stored vectors.
4. **Hermes**, live: `model.base_url` in `deploy/hermes/config.yaml` (`context_length` stays 98304). Hermes 1.x: `HERMES_MODEL_BASE_URL` in `deploy/hermes-next/kustomization.yaml`.
5. **Repo maintainer:** `SWARM_LITELLM_URL` (default in `deploy/hermes/jobs/repo-maintainer/workers.py`).
6. **`reasoning_effort`:** no change. Hermes sends `medium`, the repo maintainer `none`, OpenViking nothing, and llama.cpp accepts all three for this model. (Qwen4 refuses `medium` with HTTP 400.)
7. **Network:** replace LiteLLM (4000) by `llamacpp` (8080) in the egress rules of `deploy/hermes`, `deploy/hermes-next` and `deploy/openviking`. The rules for who may call in are in this folder (`networkpolicy.yaml`, and `mesh-policy.yaml` while Istio is there). Remove the `ollama` and `litellm` rules from `deploy/network/ingress.yaml`, and put the new servers in the table of `scripts/network-matrix.py`.
8. **Watchdog**, `scripts/healing`: `check_model`, `unload` and `RESTARTABLE` still read Ollama's log and API.
9. **Monitoring:** `OLLAMA_URL` in the GPU exporter, the alert `OllamaExporterDown`, the namespace list in the restart alert, and the GPU dashboard. The exporter and `scripts/backup.sh` use the LiteLLM image only for its Python and can keep it.
10. **Goes away:** the `ollama-embed-pin` CronJob, the `ollama-preload` Job, the `vision` alias (nothing calls it) and the `ministral_tools` hook.
11. **Check:** one chat request, one tool call, one embedding request, one stored memory found again, `scripts/gpu.sh off` and `on`, and `nvidia-smi` after 6 idle minutes.
