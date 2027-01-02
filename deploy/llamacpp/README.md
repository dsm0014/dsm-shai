# deploy/llamacpp

Two llama.cpp servers, in use since 2027-01-01 in place of Ollama and LiteLLM (spec 25). Flux stage `llamacpp`.

| Server | Address | Runs on |
|---|---|---|
| `chat` | `http://chat.llamacpp.svc:8080/v1` | the GPU; unloads after 5 idle minutes |
| `embed` | `http://embed.llamacpp.svc:8080/v1` | the CPU, always loaded, about 600 MB |

- **Model and settings:** `model.args`. It is Qwen 3.8 27B, the same file that Ollama served. Why: `specs/25-model-trial.md`.
- **Model files** are in `/home/dsm0014/models` on the PC, mounted read-only. `scripts/fetch-models.sh` downloads them at a pinned revision and checks the SHA-256. The servers download nothing and have no network access out.
- **Free the GPU for a game:** `scripts/gpu.sh off`, then `on`. The start script waits while `~/models/gpu-off` exists.
- **Any model name works.** The server answers to every name, so callers keep `chat` and `embed`.
- **Stored memories stay valid.** The same embedding file gives the same vectors: lowest cosine similarity 0.99999 over 162 texts (`scripts/compare-embeddings.py OLD_URL NEW_URL` repeats the check).

## Limits that differ from Ollama

- **Long texts for embedding.** The embedding model was made for 2048 tokens. Ollama cuts a longer text without saying so. llama.cpp refuses it with HTTP 400, which would lose a memory, so `embed` raises the limit to 8192. The vector of a long text then differs from Ollama's, so OpenViking cuts at about the same place: `max_input_tokens` 1024 in `deploy/openviking/ov.conf`, about 4096 characters.
- **One request at a time**, as with Ollama. More requests wait.
- **The GPU is not shared.** Kubernetes has one GPU to give. A second pod that asks for it stays Pending.

## Watching it

- **Is it stuck?** The watchdog reads the log: a reply that started and wrote nothing for 15 minutes counts as a fault, and the repair is a restart of `chat`.
- **Never poll `/slots`:** it loads a model that sleeps, so the GPU would never be free. `/health` and `/props` do not.
- **Is the model loaded?** `scripts/gpu.sh status`, or `model_loaded` in Grafana.

## Change the model

1. Add the file to `scripts/fetch-models.sh` with its revision and SHA-256, and run it.
2. Change `model.args`. When `-c` changes, change `context_length` in `deploy/hermes/config.yaml` too.
3. Run the tests of `specs/25-model-trial.md` first: a model can be better on paper and worse at choosing tools.
