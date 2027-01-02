# Spec 25 — Model Trial: Qwen4 and llama.cpp

**Status:** DONE (measured 2027-01-01). The switch-over is spec 28, steps 3 and 4.

## Result

- **Keep Qwen 3.8 27B. Qwen4-35B-A3B misses the gate.** On the questions in natural wording it scored 111 of 120, and the current model scored 120 of 120.
- **Serve it with llama.cpp instead of Ollama.** The same model file gives the same quality, runs about 1.7 times as fast and uses less memory. Ollama can go.
- **Stored memories stay valid.** llama.cpp on the CPU gives the same embedding vectors as Ollama: lowest cosine similarity 0.99999.

## Purpose

Decide by measurement on this PC whether Qwen4-35B-A3B on llama.cpp should replace Qwen 3.8 27B on Ollama. When it did not pass, decide whether llama.cpp serves the current model at least as well as Ollama, because that decides whether Ollama can be removed.

## Gate

Set before the trial and not changed.

| Condition | Qwen4, llama.cpp | Qwen 3.8 27B, llama.cpp |
|---|---|---|
| Matches or beats the current setup on every saved test, memory included | **fail** (natural wording) | pass |
| At least 60 tokens/s with a 64K context | pass: 67 to 75 | pass on average, not every time: 53 to 68, average 62 |
| Leaves 2 GB of RAM free | pass: 3.3 GB | pass: 3.4 GB |

Qwen4's miss is not noise (Fisher's exact test, p = 0.003). It comes from one question, "What changed in dsm-realm this week?": in 9 of 15 tries it first searched the disk for the repository, which the test counts as the wrong tool. Qwen4 was better on the original wording (134 of 135 against 124, p = 0.005), so the two models tie when all requests are added up (245 and 244 of 255). The gate asks for every test, so it is a miss.

## Scores

Tests run three times unless noted, in the same way for all three. "Current" is the live Ollama.

| Test | Current: 27B, Ollama | Qwen4, llama.cpp | 27B, llama.cpp |
|---|---|---|---|
| Hermes, first tool choice, natural wording (of 40) | 40, 40, 40 | 36, 37, 38 | 39, 39, 40 |
| Hermes, first tool choice, original wording (of 45) | 41, 41, 42 | 44, 45, 45 | 44, 43, 43 |
| Recorded swarm steps usable on the first try, two runs (of 26) | 26, 26 | 26, 26 | 26, 26 |
| Swarm step, median / longest | 20 s / 80 s | 12 s / 42 s | 9 s / 40 s |
| Memory notes with every fact stored (of 11) | 11, 11, 11 | 11, 11, 11 | 11, 11 (two runs) |
| Memory note, median / longest | 56 s / 157 s | 25 s / 38 s | 32 s / 60 s |
| Says so when the answer is not in the text | 36 of 36 | 60 of 60 | 36 of 36 |
| Answers when it is in the text | 18 of 18 | 30 of 30 | 18 of 18 |

- **Invented facts:** every stored memory of the first two or three runs was read. None holds an invented name, number or date. Each setup bent a detail once: Qwen4 wrote a future visit in the past tense, and the 27B turned "next time check `df -h /data` first" into "before running backup jobs" (Ollama) and "before relying on disk space" (llama.cpp).
- **What the tests are:** the saved "80 Hermes requests" are 16 prompts, five times each, on one captured Hermes request. A ninth prompt was added to the original set since. The memory test counts a fact only when it is outside the copy of the chat that OpenViking stores beside it.

## Speed and memory

Same prompts, 300 tokens written, one request at a time.

| | Current: 27B, Ollama | Qwen4, llama.cpp | 27B, llama.cpp |
|---|---|---|---|
| Context | 96K | 64K | 96K |
| Writing, short prompt (tokens/s) | 48 to 49 | 64 to 72 | 76 to 87 |
| Writing, 32K prompt | 41 to 42 | 69 to 79 | 59 to 67 |
| Writing, 60K prompt | 37 | 67 to 75 | 53 to 68 |
| Reading, 60K prompt | 1490 to 1540 | 1670 to 1940 | 1620 to 1630 |
| First token, short prompt | 0.3 to 0.4 s | 0.2 to 0.3 s | 0.2 to 0.3 s |
| First token, 32K prompt | 18 s | 16 to 21 s | 18 s |
| First token, 60K prompt | 40 to 41 s | 31 to 35 s | 36 to 37 s |
| Most GPU memory used (of 16376 MiB) | 15451 | 15130 | 14981 |
| Lowest available RAM (of 24 GB) | 5.0 GB | 12.4 GB, or 3.3 GB if the mapped model file is counted as used | 11.9 GB, or 3.4 GB if the mapped model file is counted as used |

- **Why it is faster:** the model file holds a small head that drafts the next tokens, and llama.cpp uses it (`--spec-type draft-mtp`). Without it llama.cpp writes 40 tokens/s at 60K, about as fast as Ollama. The gain depends on the text, which is why the figures spread.
- **RAM:** the kernel can drop the mapped model file, so the real free memory lies between the two figures. Ollama's server held about 9.5 GB that cannot be dropped.
- **88K tokens** in one prompt also work on the 27B with llama.cpp: 47 tokens/s, first token after 61 s.
- **Unloading:** after 5 idle minutes the GPU memory falls to what it was before, and the next request is answered in 4 s.

## Embeddings

Same file (nomic-embed-text v1.5), Ollama against llama.cpp on the CPU, 162 texts up to 4000 characters: lowest cosine similarity 0.9999909, 768 numbers, length 1. The same text with and without a task prefix gives 0.97 on both, so the test can see a mismatch. OpenViking sends no prefix, and that stays so.

- **Texts over 2048 tokens differ.** Ollama cuts them silently and llama.cpp refuses them. `deploy/llamacpp/README.md` has the setting that keeps them close (0.96 to 0.99).
- **Slower, but small:** about 0.3 s for a text in place of 0.04 s. It frees GPU memory.

## Behavior

- `deploy/llamacpp` holds the chat server and the CPU embedding server. No Flux stage points there, so nothing is deployed. Its README lists everything that changes at the switch-over.
- `scripts/fetch-models.sh` downloads the model files at a pinned revision and checks them.
- `scripts/gpu.sh off | on | status` frees the GPU for a game. Nothing is scaled, deleted or suspended: the server's readiness probe fails while the file `gpu-off` exists, so no request can load a model again. Chat, memory extraction and embeddings fail until `on`. The Telegram command `/gpu` (spec 26) calls it, and the watchdog reports the state as `off`.

## Settings measured

- **27B:** `deploy/llamacpp/model.args`, llama.cpp b13880.
- **Qwen4** (UD-IQ4_XS, 20.5 GB plus an 11.5 GB table read from the SSD): `-c 65536 --n-cpu-moe 18 --load-mode mmap --lazy-mode on -ctk q4_0 -ctv q4_0 -fa on -b 2048 -ub 2048 -t 8 --cache-ram 0 --spec-type draft-mtp --spec-draft-n-max 2`, thinking `high`. Without the draft head it reached 59 to 61 tokens/s at 60K.
- Swarm steps ran without thinking, at temperature 0.7 and top-p 0.8, in all three setups.

## Not measured

- Long tasks with many tool calls. The tests score the first step only.
- llama.cpp inside the cluster. The same start script, settings and restrictions ran in a container on the PC.
- `gpu.sh off` with the new readiness probe live, because the probe has to be merged first.
- Ollama with a smaller prompt cache, and Qwen4 with a 96K context.

## Acceptance Criteria

- [x] Both models measured on the same tests, repeated, with the spread.
- [x] The embedding servers compared on the same weights.
- [x] The live Ollama answers a chat and an embedding request after the trial.
- [ ] `gpu.sh off` and `on` checked live with the probe deployed.
