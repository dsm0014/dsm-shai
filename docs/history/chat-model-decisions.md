# Chat model decisions (November 2026 to January 2027)

**History.** The sections were moved here unchanged on 2027-01-01. The model in use is still Qwen 3.8 27B, now on llama.cpp: [`deploy/llamacpp/README.md`](../../deploy/llamacpp/README.md) and [spec 25](../../specs/25-model-trial.md). The figures below were measured on Ollama, which is removed.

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

## Decision: Ministral 3 14B (2026-11-20)

**Superseded 2026-12-31 (above).** The chat model was `ministral-3:14b`. Benchmark (21 recorded swarm worker steps, production verifiers, first-try pass): `ministral-3:14b` 21/21 (mean 44 s), `gemma4:12b` 11/21 (48 s; empty replies and missing code blocks), `ministral-3:8b` 0 of 8 run (it never names the file), `qwen3.5:9b` 5/21 (99 s). The other candidates and the older models were deleted from the volume (about 42 GB).

| Measurement (65536 context, embed resident) | Result |
|---|---|
| `q8_0` KV cache | 14 GB, 4% CPU / 96% GPU, device 15.3 of 16.4 GB: spills to the CPU |
| `q4_0` KV cache (now) | 11 GB, 100% GPU, device 12.8 of 16.4 GB |
| Idle, nothing loaded but the embedding model | about 1 GB, 0% utilization |

- **No thinking mode:** `reasoning_effort` other than none is rejected (HTTP 400, "does not support thinking"). Hermes sets none.
- **Tool calls:** Ollama 0.40.16 does not parse the model's `name[ARGS]{json}` format, on `/v1/chat/completions` or `/api/chat`: the call arrives as text. `deploy/litellm/ministral_tools.py` (LiteLLM callback) rewrites a non-streamed reply that consists only of such calls, for tools named in the request, into `tool_calls`. Hermes therefore runs with `streaming: false`. Retest after an Ollama upgrade and delete the hook if it parses natively.
- **Capacity:** one loaded copy serves everyone one request at a time (`OLLAMA_NUM_PARALLEL=1`); more agents queue and add latency, not VRAM. `NUM_PARALLEL=2` would add roughly 2 to 3 GB of KV cache and about halve each generation's speed. LiteLLM's `max_parallel_requests: 2` rejects a third concurrent chat request.

## Decision: chat model and 64K context (2026-11-16)

**Amended 2026-11-16 (later): the chat model is now `qwen3.5:9b`.** `llama3.1:8b` scored 21/40 on a replay of Hermes's real request (its Ollama template forces a tool call on every turn); `qwen3.5:9b` scored 40/40 with thinking on, loads at 64K in 6.43 GiB with the embedding model beside it (device 9.7 of 16 GiB), and has a 256K native context. Details and the thinking-mode requirement are in `deploy/hermes/README.md`, "Why Hermes failed". `llama3.1:8b`, `qwen3:14b` and any benchmark leftovers stay on the PVC but are no longer preloaded. The text below is the earlier decision, kept for the reasoning on `qwen3:14b`.

Hermes Agent refuses any model below 64K context. `qwen3:14b` cannot serve 64K, but not because of VRAM: its trained context length is 40960 (`ollama show qwen3:14b`), and Ollama clamps any larger `num_ctx` to it. Measured 2026-11-16: asking for 64000 loads at 40960 and uses 11.79 GiB of the 16 GiB. (An earlier version of this note blamed the card.) The same cap applies to every `qwen3` 8b/14b tag, so only models with a native context of at least 64K qualify. The chat model is now `llama3.1:8b`, which runs at 64K with `q8_0` KV and fits beside the embedding model. `qwen3:14b` stays on the PVC for rollback but is no longer preloaded.

## Measured (RTX 4080, 16376 MiB total)

Chat at 64K (`llama3.1:8b`, the current configuration):

| State | Measured | Source |
|---|---|---|
| Chat loaded at 65536 context | 8.9 GiB model VRAM, 100% GPU | `ollama ps` |
| VLM after swap (65536 context) | 4.11 GiB | `ollama ps` |
| Long prompt | 46,841 tokens accepted, no truncation; early marker recalled correctly at 5k, 21k and 47k tokens | API |
| Tool call | well-formed `tool_calls` | API |
| Swap | VLM evicts chat; chat reloads in about 4 s after eviction | API |

Earlier baseline with `qwen3:14b` at 32k (kept for reference):

| State | Measured | Source |

| State | Measured | Source |
|---|---|---|
| Chat (`qwen3:14b`) + embed, steady state | 11.09 + 0.31 GiB model VRAM; 12.9 GiB device used | `ollama ps`, `nvidia-smi` |
| VLM (`qwen2.5vl:3b`) + embed after swap | 3.17 GiB model VRAM | `ollama ps` |
| Chat context | 32768 tokens, 100% GPU (`size_vram == size`) | `ollama ps` |

Spec estimate for steady state was 14.0 GiB, which included a 1.0 GiB display reserve; the measured device figure of 12.9 GiB includes the display and CUDA context, so the 15.0 GiB ceiling holds with about 2 GiB to spare.

## Verified behaviour

- Long prompt: 28,843 tokens accepted at 32k context, completes with `finish_reason: stop`, both markers recalled.
- Tool call: `tool_calls` response with well-formed arguments.
- Swap: VLM request evicts chat and leaves embed resident; chat request evicts VLM and leaves embed resident. No OOM in the server log.
