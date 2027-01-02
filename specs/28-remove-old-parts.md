# Spec 28 — Remove the Old Parts

**Status:** DONE (2027-01-02). The kept volumes are decided on after 2027-01-31.

## Purpose

Take out what the Claude app, Telegram, Hermes 1.x and one local model replace, so that there is less to run, secure and repair. The owner approved this on 2027-01-01. Tag `v1.0.0` is the full stack before the first removal.

## Order

Each part goes in its own pull request, so each can be put back by reverting one commit.

| Step | Part | Needs first |
|---|---|---|
| 1 | Open WebUI and the ops service | its volume protected from pruning, a fresh backup |
| 2 | Swarm, and the in-cluster env-health job | the maintainer keeps the gate code that it shares with the swarm |
| 3 | LiteLLM and its Postgres | every caller points at the model server directly |
| 4 | Ollama | another server that passes the model trial (spec 25) and gives the same embeddings |
| 5 | Istio | network policies proven to block what Istio blocked, and another way in for Grafana and the realm |

## Behavior

- **Data is kept for 30 days**, until 2027-01-31: volumes `open-webui-data`, `data-postgres-0` and `ollama-models` stay in the cluster. Their claims are not pruned. Removing them after that date is a separate decision of the owner.
- Git restores configuration, not data. Backups of Open WebUI and the LiteLLM database carry the restic tag `v1.0.0`, locally and off the PC.
- The namespaces stay, because the kept volumes live in them.
- The canary stays in `ops`: the watchdog and the fire drill (spec 27) use it.
- Checks, alerts, backups and repairs that name a part change in the same pull request as the part.
- The live Hermes 0.23.1 is not removed here.
- Flux never deletes a namespace or a resource type of Istio: `istio-system`, with the old certificates, stays until the owner deletes it.
- Step 2: the maintainer keeps only the rules it uses, beside its own code. It starts nothing, and in this repository it only observes. `/opt/data/swarm` stays on the volume. The watchdog took over what env-health alone checked: calls from Hermes through the mesh, and the stop files.
- Step 5 goes in three pull requests: the network policies beside Istio; the mesh switched off while Istio is still installed, tested with `scripts/network-matrix.py`, which tries the forbidden connections too; then Istio itself. If the test finds a difference, the second one is reverted.

## Acceptance Criteria

- [x] Tag `v1.0.0` and its release exist; the volumes are protected; the backups were read back and copied off the PC.
- [x] Step 1 is live: no Open WebUI or ops pods, and `open-webui-data` still bound. 2027-01-01.
- [x] The nightly backup passes without the removed parts: 7 snapshots in 10 minutes, the same 7 off the PC, and every service back. 2027-01-02.
- [x] Step 2 is live: nothing starts swarm work, and the first maintainer pass on the new code succeeded in all four repositories; the realm answers. 2027-01-01.
- [x] Step 3 is live: Hermes, OpenViking and the delegated worker answer without LiteLLM. 2027-01-01.
- [x] Step 4 is live: llama.cpp serves the same model, and `data-postgres-0` and `ollama-models` are still bound. 2027-01-01.
- [x] The network policies of `deploy/network` are live beside Istio, and `scripts/network-matrix.py` finds no difference: 117 connections from 8 pods. 2027-01-01. They also refuse a new pod for its first seconds, which broke a maintainer pass until #398.
- [x] The mesh is off, and the same test finds no difference: 89 connections from 7 pods. 2027-01-02. It first cut the Claude Code relay off from OpenViking for half an hour; the test showed it, and #410 fixed it.
- [x] Step 5 is live: every connection that Istio refused is still refused (89 connections from 7 pods, no difference), a new pod still starts, and both pages answer through the router. 2027-01-02.
