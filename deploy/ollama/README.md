# deploy/ollama

Ollama inference (spec 02). Single replica, `Recreate`, RTX 4080 via `RuntimeClass nvidia`, ClusterIP `ollama.ollama.svc:11434`.

## Models (pinned tags, never `latest`)

| Role | Tag | Notes |
|---|---|---|
| Chat | `hf.co/unsloth/Qwen3.8-27B-GGUF:UD-IQ3_XXS` (3-bit, thinking on by default) | measured at 65536 tokens of context: 12.2 GB, 100% GPU, `q4_0` KV cache. See "Decision: Qwen 3.8 27B" below |
| Embedding | `nomic-embed-text:v1.5` | 768-dim; pinned resident |
| VLM | `qwen2.5vl:3b` | image description verified |

Models live on the `ollama-models` PVC (50Gi, `local-path` on the WSL ext4 volume). It also holds models that nothing uses: `ministral-3:14b` for a rollback, and `qwen3.5:9b`, `gpt-oss:20b` and `gemma4:12b-it-qat` from tests.

This part is planned to be replaced by llama.cpp if the model trial succeeds (spec 28 step 4).

## Scheduling

- `OLLAMA_CONTEXT_LENGTH=98304` (since 2027-01-01; 65536 filled up during ordinary questions). The live Hermes must be set to the same number. Measured at this size: the chat model takes 13.0 GB of GPU memory, and the embedding model 0.3 GB beside it.
- Flash attention on, KV cache `q4_0`, `NUM_PARALLEL=1`, `MAX_LOADED_MODELS=2`, `KEEP_ALIVE=10m`.
- `ollama-preload` Job pulls the three models and warms them. Idempotent: a re-run with models present completes in seconds with no re-download.
- `ollama-embed-pin` CronJob (every 5 min) re-pins the embedding model with `keep_alive: -1`. Needed because `/v1/embeddings` has no keep-alive parameter, so any embedding call resets the model to the default 10m.

- **Free the GPU:** `scripts/gpu.sh off` unloads every model and keeps them out until `scripts/gpu.sh on`. The readiness probe fails while `/root/.ollama/gpu-off` exists on the volume, so no request reaches the server, and the Flux stage `inference` is not ready.
- **Next server:** the trial in `specs/25-model-trial.md` found llama.cpp faster with the same model file. `deploy/llamacpp` is ready and not deployed.

## Decision: Qwen 3.8 27B (2026-12-31)

**The chat model is now Qwen 3.8 27B** (`hf.co/unsloth/Qwen3.8-27B-GGUF:UD-IQ3_XXS`). Same card and `q4_0` KV cache. Everything in this section was measured at a context of 65536.

| Test | `ministral-3:14b` | Qwen 3.8, thinking on | Qwen 3.8, thinking off |
|---|---|---|---|
| Hermes first tool choice, original 40 requests | 39 | 38 | not run |
| Hermes first tool choice, 40 requests in natural wording | 17 | 40 | not run |
| Swarm replay: 26 steps from merged PRs, usable on the first try | 24 | 21 (16 within the 8000-token and 180 s limits) | 24 (26 passed the old checks, but 2 held the file twice) |
| Swarm step, median / longest | 15 s / 61 s | 154 s / 348 s | 29 s / 160 s |
| OpenViking extraction, 11 test notes: notes with every checked fact stored | 8 | 11 | 6 |
| OpenViking extraction per note | 1 to 30 s | 35 to 161 s | 2 to 27 s |
| Speed | about 63 tokens/s | about 46 tokens/s | about 46 tokens/s |
| Peak GPU memory (of 16376 MiB) | 13673 MiB | 14829 MiB | not measured |

- **Thinking is set per consumer:** on for Hermes (`medium`) and OpenViking (it sends nothing, and the model thinks by default), off for the swarm, which is gone since (`none`). With thinking on, the model used all 16000 test tokens thinking on 5 swarm steps (4 check scripts and `pure/decor.js`) and returned nothing.
- **Doubled files:** with thinking off, 2 of 26 swarm replies held the file twice. The same two steps were clean on 8 of 8 repeats, so the `file_block` verifier now rejects such a reply and the normal retry handles it.
- **Cost:** one generation runs at a time, so a Hermes message can wait behind a memory extraction, which now takes about a minute instead of seconds. The first request after 10 idle minutes also waits 60 to 85 s for the model to load.
- **Limits of the evidence:** each step and note was run once per setup, the test notes were invented, and long multi-step Hermes tasks were not compared.
- **The tag is not a digest:** Hugging Face can replace the file behind it. Ollama only re-downloads it when the preload Job runs again.
- **Rollback:** revert the pull request. `ministral-3:14b` stays on the volume.

## Limits (read before wiring callers)

- **Prompt limit = loaded context.** Ollama cuts a longer prompt to about half the context, with only a `truncating input prompt` warning in its log. Callers must stay under 98304 tokens, and a model with a smaller native context is clamped to that.
- **The embedding model can be evicted** by a model swap or a cold chat load. It reloads in under a second, and `ollama-embed-pin` loads it again every 5 minutes.
- **Cancelled requests keep running.** LiteLLM holds its connection open when its caller gives up, so Ollama finishes the reply (2027-01-01).
- **Host memory pressure at load.** The pod's 12Gi limit triggers `disabling mmap ... due to host memory pressure` when a model loads. It costs speed only.
- ClusterIP only. LiteLLM, the metrics exporter and the jobs in this namespace may call it; the mesh and `deploy/network` refuse everyone else.

Earlier decisions and their measurements (`llama3.1:8b`, `qwen3:14b`, `qwen3.5:9b`, `ministral-3:14b`): [`docs/history/chat-model-decisions.md`](../../docs/history/chat-model-decisions.md).
