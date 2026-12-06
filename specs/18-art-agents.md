# Spec 18 — Art Agents (OpenAI image generation for the Etsy shop)

**Status:** PLANNED — BLOCKED on the owner creating an OpenAI account, generating an API key, and setting a monthly spend limit. Nothing in this spec may be deployed or have its key created until that is done.

## Purpose

Generate original Bluegill and Crappie artwork for the `dsm0014/etsy-fishing-shop` project using OpenAI image generation, routed through the existing LiteLLM gateway, with a hard monthly spend cap and owner review before anything is published. This is the only cloud model call the cluster is allowed to make besides Haiku (spec 12), so it is written as a narrow, explicit amendment to the design constraint in `CLAUDE.md`.

Depends on specs 07 (SOPS secrets), 08 (mesh egress), 09 (LiteLLM gateway and virtual keys), 10 (Flux delivery).

## Amendment to the design constraint

`CLAUDE.md` says everything runs locally, with Claude Haiku as the one exception. This spec adds one more exception, scoped as follows. The implementation PR must update `CLAUDE.md` to match.

- Allowed: OpenAI image generation (the `art-image` alias) and nothing else.
- Not allowed: OpenAI chat, embedding, or tool models; any OpenAI call from a pod other than the art job; direct calls from Hermes, OpenViking, or Open WebUI.
- LiteLLM keeps the single routing point. Neither Ollama nor the cluster gets an OpenAI credential directly.

## Behavior

**Account and key (owner, manual, before any code runs)**
- The owner creates an OpenAI account, adds billing, and sets a monthly usage limit (recommended: a small fixed cap, e.g. USD 20, stated in the spec's acceptance record once chosen).
- The owner creates one API key scoped to image generation, named `dsm-shai-art`.
- The owner checks OpenAI's Services Agreement and Terms of Use for commercial ownership of generated images. Output is not sold until this is confirmed.
- The key is written to a SOPS-encrypted Secret (spec 07) and never appears in git in plaintext, in a ConfigMap, or in logs.

**LiteLLM routing (spec 09)**
- A new model entry in the LiteLLM ConfigMap maps the stable alias `art-image` to the OpenAI image model. The exact model name is verified at implementation time against OpenAI's current model list; `gpt-image-1` is the name in the research, but a newer model may replace it.
- A new virtual key `art` is created with: an allowed model list of `art-image` only, a monthly budget cap, and a rate limit. The cap is enforced by LiteLLM, not by the job.
- The `art` key is delivered as a SOPS Secret, like the existing `hermes`, `openviking`, and `open-webui` keys.

**Network (spec 08)**
- The LiteLLM pod is the only pod allowed to reach OpenAI. The Squid allowlist (`deploy/istio/egress/squid.conf`) gains exactly one host, `api.openai.com`, on the restricted listener, and the AuthorizationPolicy `squid-from-hermes` is extended to the LiteLLM service account only for that host. Hermes itself gains no new reach.
- Direct egress from any other pod stays denied.

**Art job**
- A Kubernetes Job (not a CronJob, because generation is run on demand) in namespace `hermes`, named `art-generator`. It is not labeled `app.kubernetes.io/name: hermes` so no Hermes-only policy applies, and it has no cluster credentials.
- Input: a batch file (JSON) listing species, pose or scene, and a prompt template. Batch files live in the etsy-fishing-shop repo under `batches/`.
- Output: PNG files and a JSON manifest per batch, written to the PVC subpath `art/raw/<batch-id>/`. Each manifest entry records the prompt, model name, timestamp, file SHA-256, and estimated cost.
- Refuses to start a batch if the estimated cost exceeds a per-batch ceiling (default USD 2, set in the batch file and checked by the job).
- Calls only `http://litellm.litellm.svc:4000/v1` with the `art` key. It never calls OpenAI directly.

**Human review and publishing**
- Raw output is not published or committed automatically. The owner reviews PNGs, then copies chosen files into the etsy-fishing-shop repo, where the human design layer (layout, text, product mockup) is added.
- Nothing in this spec publishes to Etsy. Listing is a separate spec in etsy-fishing-shop.
- Each published product must carry the AI disclosure required by Etsy's rules (see `etsy-fishing-shop/.specter/policy/etsy-ai-disclosure.md`).

## Non-goals

- No chat, embedding, or tool model through OpenAI.
- No automatic Etsy publishing or listing.
- No local image model on the 16 GB GPU in this spec. A local SDXL or Flux alternative would need its own VRAM budget and is out of scope.
- No storage of generated art in the dsm-shai git repository.

## Acceptance Criteria

Blocked (owner):
- [ ] OpenAI account created with billing and a monthly usage limit recorded in the spec's status note.
- [ ] Scoped API key `dsm-shai-art` created and written to the SOPS Secret; no plaintext in git.
- [ ] OpenAI commercial-use terms for generated images checked and recorded (owner note in `etsy-fishing-shop/.specter/art/gpt-image-generation.md`).

Implementation (after unblock):
- [ ] `CLAUDE.md` amended with the exception scoped above, in the same PR as the code.
- [ ] LiteLLM config has an `art-image` alias that resolves to the verified OpenAI image model; the `art` virtual key allows only `art-image` and has a budget cap enforced by LiteLLM.
- [ ] A request through LiteLLM with the `art` key generates one image; a request for any other alias with that key returns 403.
- [ ] Squid allows `api.openai.com` only from the LiteLLM service account; a direct request from the Hermes pod to `api.openai.com` is refused.
- [ ] The `art-generator` Job runs one batch of 3 images; the manifest records prompt, model, SHA-256, and cost; files land under `art/raw/<batch-id>/`.
- [ ] A batch whose estimated cost exceeds its ceiling is refused before any call is made.
- [ ] No OpenAI key appears in the repo, the ConfigMap, the manifests, or pod logs (verified by grep after a run).
- [ ] Flux reconciles the new manifests; `make test` passes.

## Open questions

- Which OpenAI image model to pin, and its current per-image price (research reports $0.02 to $0.19, unverified).
- Whether a per-day cap is needed in addition to the monthly LiteLLM budget.
