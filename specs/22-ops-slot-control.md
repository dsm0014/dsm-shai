# Spec 22 — Model Slot Status and Release

**Status:** IN PROGRESS (built; live checks open)

## Purpose

Free a stuck model slot, and see why a chat hangs, from the phone. Depends on specs 02, 04, 09 and 21.

## Behavior

- A small service `ops` is registered in LiteLLM as the model `ops`. It runs no LLM, so it works while both `chat` slots are busy.
- `status` reports the model state, pod readiness, and timeouts, refusals and errors from the last 15 minutes. It never returns prompt text.
- `free` restarts the Hermes deployment, waits for the old pod to go, then restarts Ollama.
- Only an exact command acts. Only the `open-webui` key may use the model, and only LiteLLM may connect to the service.
- The same two commands run as `make slot-status` and `make slot-free`.

## Acceptance Criteria

- [ ] `status` and `free` answer through LiteLLM with the `open-webui` key.
- [ ] `free` during a long generation leaves Ollama idle.
- [ ] A pod other than LiteLLM cannot connect to `ops.ops.svc:8080`.
