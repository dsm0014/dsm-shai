# Spec 21 — Hermes from the Phone (Tailscale and Open WebUI)

**Status:** IN PROGRESS (manifests written; nothing verified live yet)

> **Removed 2027-01-01** ([spec 28](./28-remove-old-parts.md)). Open WebUI no longer runs; this spec is kept as history.

## Purpose

Let the owner talk to the Hermes agent from a phone, without a public endpoint and without a third-party chat service. Depends on specs 04 (Hermes), 05 (Open WebUI), 08 (mesh) and 09 (LiteLLM).

## Behavior

- Path: phone, tailnet HTTPS (`tailscale serve`), Istio ingress gateway, Open WebUI, LiteLLM model `hermes`, Hermes API server (port 8642), and from there the usual `chat` model.
- Tailscale runs in WSL as a user service with userspace networking (`scripts/systemd/tailscaled.service`), so it needs no root and no TUN device. Tailscale Funnel (public internet) is never enabled.
- The Hermes API server starts only when Secret `hermes-api` provides a key. LiteLLM holds the same key in Secret `litellm-hermes-api`. The mesh admits only LiteLLM's identity on port 8642.
- Only the `open-webui` virtual key may use the model `hermes`. Whoever can use it can run commands in the Hermes pod, which holds the GitHub and Claude tokens, so Open WebUI keeps its login and closed signup.
- Commands that Hermes flags as dangerous are refused on this interface (`approvals.unattended_mode` keeps its default, deny), because chat completions cannot show an approval prompt.
- Open WebUI accepts any `*.ts.net` host name. The real tailnet name is not committed, because the repository is public.
- Out of scope: control of the cluster or of Windows from Hermes, and any change of the `chat` model.

## Acceptance Criteria

- [ ] From the phone on mobile data, the tailnet URL shows the Open WebUI login page.
- [ ] `hermes` is listed in Open WebUI and answers a message; the Hermes log shows an `api_server` session.
- [ ] A request to the model `hermes` with the `openviking` virtual key is refused.
- [ ] A pod other than LiteLLM cannot connect to `hermes-api.hermes.svc:8642`.
- [ ] After `wsl --shutdown` and a restart, the phone path works again without manual steps.
