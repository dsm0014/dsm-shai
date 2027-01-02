# Task List: Remaining Work

**As of 2027-01-01.** Only work still to do. Legend: `[ ]` not started, `[~]` started. Remove an item when it is done. Sizes: XS a few lines, S under an hour, M a session, L several sessions or needs you.

Markers: `[needs-owner]` = needs the cluster, a second device, a decision or the owner. The swarm is gone (spec 28 step 2), so nothing picks up tasks by itself.


## 0a. The redesign (specs 23 to 28)

**Needs you**

- [ ] [needs-owner] **Replace the GitHub token (S, urgent):** make a new `GITHUB_PAT`, then revoke the old one.
- [ ] [needs-owner] **Telegram (S):** create a bot with @BotFather, run `bash scripts/setup-telegram.sh` on the PC, merge the pull request it opens. Until then alerts, the digest and the private chat reach nobody.
- [ ] [needs-owner] **Outside monitor (XS):** create a check at healthchecks.io (period 1 minute, grace 10 minutes), then `bash scripts/setup-heartbeat.sh`. Until then nobody notices when the PC is off.
- [ ] [needs-owner] **Claude login (XS):** run `claude auth login` before 2027-01-19, or Remote Control stops. Turn on "Require trusted devices" in the Claude account.
- [ ] [needs-owner] **First session from the phone (XS):** open `dsm-shai` in the Claude app, and check that it gets its own worktree.
- [ ] [needs-owner] **Key file (XS):** `chmod 600 ~/.ssh/personal-gitea-digital-ocean`; other users of this PC can read it.

**Can be done without you**

- [x] **Model trial (L, spec 25):** Qwen4 lost narrowly; llama.cpp replaces Ollama with the same model. Switched over 2027-01-01.
- [x] **Back up the 1.x Hermes volumes (S):** `hermes-next-home` and `hermes-tasks-home` are in `scripts/backup.sh`. The restore drill reads every tag it finds, so it needed no change. Still to confirm: the first nightly run with them.
- [x] **Remove LiteLLM and Ollama (M, spec 28 steps 3 and 4):** done 2027-01-01. Cancelling a Hermes task now stops the model. The volumes stay until 2027-01-31.
- [ ] **Delete the unused LiteLLM keys (S):** `litellm-key` in the Secrets of `hermes`, `hermes-tasks` and `openviking`, and the whole `hermes-next` Secret. Nothing reads them.
- [ ] **Smaller image for the GPU exporter and the backup helper (S):** both still use the LiteLLM image, only for its Python, `sh` and `tar`.
- [ ] **Remove Istio (L, spec 28 step 5):** the mesh off first, tested with `scripts/network-matrix.py`, then the uninstall. Last and alone.
- [ ] **Memory part of the full test (S, spec 27):** `memory_round_trip()` in `scripts/healing/fulltest.py` asks an instance without memory. Tell the fact to the live Hermes, then set `FULLTEST_MEMORY=on`.
- [ ] **Automatic repairs (XS, spec 27):** set `HEAL_MODE=auto` after a clean week in report-only mode.
- [ ] **Improvement loop (L, spec 29):** not written yet.
- [ ] [needs-owner] **Kept data (XS, from 2027-01-31):** decide whether `open-webui-data`, and the volumes of LiteLLM and Ollama, can be deleted.

## 0. Hermes jobs (specs 11, 12, 16)

- [~] **Spec 16 (repo maintainer):** only observes in this repository and merges in the other three. Open: the `[needs-owner]` path live, and branch protection on `main` of `etsy-fishing-shop`.
- [ ] [needs-owner] **Nightly cron (S):** Hermes cron scripts cannot get `GITHUB_TOKEN` (stripped by design), so the nightly specter entry would fail with a 401 when resumed. Move it to a CronJob like the maintainer (see `deploy/hermes/maintainer-cronjob.yaml`).
- [ ] [needs-owner] **Two dead cron entries (XS):** the live Hermes still lists `swarm-example` and `swarm-repo-work`, both paused. Their scripts are gone. Remove them with `hermes cron remove <id>` in the pod, or leave them paused.
- [ ] [needs-owner] **Close spec 12 (S, needs you):** the console check is confirmed (owner, 2026-11-19). The last open check, a `vision` request through LiteLLM, fell away when LiteLLM was removed. Say so if the spec may be set to DONE.

## 0b. Spec 15: Discord

Decide first whether it is still wanted: Remote Control and Telegram now cover the phone, and the swarm commands have nothing to start.

Egress (two Squid listeners) and the wrapper's research mode are written and tested offline. Do these in order.

- [ ] [needs-owner] **Needs you (S):** create the Discord application and bot (Message Content Intent on, Server Members Intent off), invite it to a private server, give me the token, your user ID and the channel ID through `sops`; I never see them in plaintext in the repo.
- [ ] [needs-owner] **`quick_commands` test (S):** on a throwaway command, find out whether the LLM is bypassed, how arguments and stdout and the exit code behave, the timeout and working directory, and whether a non-admin is blocked.
- [ ] [needs-owner] **Build with `/do-spec` (L):** the `hermes-discord` secret, gateway config (`discord_admin` off, allowlists), README, then the live criteria. Leave out `swarm-chat.sh`.

## 0c. Spec 18 (proposed, later): image generation for other projects on the ChatGPT subscription, no API key

Why: shai should be able to generate art for projects in an automated way. **Not for the realm's first pass:** the owner makes the realm art by hand from the prompts in dsm-realm `art/PROMPTS.md`, so nothing here blocks the realm. Same idea as spec 12: the owner's subscription through OpenAI's own CLI (Codex), no API key and no API billing. Consequence: **not through LiteLLM**, which never gets this provider (the spec 12 rule), so there is no `art` alias, no virtual key and no per-image budget; the limits are the plan's usage allowance and a local counter. Open points found in research (OpenAI docs and community bridges, December 2026): OpenAI recommends API-key auth for programmatic and CI use; the Free plan does not support Codex image generation; image limits are not a published fixed number; community reports disagree on whether headless `codex exec` writes a real image file; third-party tools that call the ChatGPT backend directly are unofficial and are not an option here, only the `codex` CLI itself. Do not hardcode an image model name: it is named differently across sources, check the CLI at implementation time. Nothing here is for the swarm until the spike and the spec exist.

- [ ] [needs-owner] **Spike on your machine (S, needs you):** `codex login` with your ChatGPT account, confirm `codex login status` says ChatGPT (not API key), ask `codex exec` for one small image, and record the CLI version, whether a real PNG lands on disk headlessly and where, what it consumed from the plan allowance, and any refusal or limit message. This decides everything below; write the findings into spec 18.
- [ ] [needs-owner] **Choose the scope (S, needs you):** (A) artwork batch run from your machine, no cluster change at all (proposed for the first project that needs it: a batch of 50 to 100 assets, once), or (B) an in-cluster wrapper so Hermes or the realm can request images on demand. Do B only if a recurring need appears; record the choice in spec 18.
- [ ] [needs-owner] **Write spec 18 with `/new-spec` (M):** scope A or B, the exact subprocess contract, limits, and live checks; add it to `specs/00-index.md`. For B, add the exception to `CLAUDE.md` Design Constraints next to the spec 12 one.
- [ ] [needs-owner] **B only: Codex CLI in the Hermes image (M):** pin the Codex CLI version in `scripts/versions.env` and the image build; no API key anywhere in the pod.
- [ ] [needs-owner] **B only: ChatGPT login as a secret (M, needs you):** Codex keeps file-based ChatGPT auth that refreshes itself, so the login file must live on a writable volume, not only in a read-only secret; decide the storage, keep any seed copy as SOPS ciphertext only (`docs/secrets.md`), and never print or log the file.
- [ ] [needs-owner] **B only: wrapper `codex-image.sh` (M):** modelled on `claude-haiku.sh`: callable only from the Hermes pod, image generation only (no shell, no file access beyond one output directory), a daily counter file, a `disabled` kill switch, an audit line per call, and offline tests with a fake `codex`.
- [ ] [needs-owner] **B only: egress (M, spec 08):** exact hostnames for the Codex backend and its sign-in, found by watching a real run, on a Squid listener in `deploy/istio/egress/squid.conf` (443 CONNECT only, no wildcards); LiteLLM egress stays closed.
- [ ] [needs-owner] **B only: live checks and docs (S):** one image through the wrapper, the counter increments, the kill switch stops it, nothing else left the cluster; document in `deploy/hermes/README.md`.
- [ ] [needs-owner] **Generator tool (M, offline, after the spike; design carried over from dsm-realm's earlier plan, commit 1cf902a `TASKS.md`):** a standard-library script (for example `scripts/genart.py`) with one backend, `codex`, run as a subprocess with an argument list (never a shell string) in a scratch directory under the narrowest sandbox that works. Inputs: a per-project manifest (id, size, prompt, transparent) and a shared style prefix. dsm-realm `art/PROMPTS.md` (a style block plus five sheet prompts) is the worked example of a style prefix and sheet layouts, made by hand for the first pass. It builds each prompt, applies a per-image timeout, collects the PNG, and appends one line per image to a provenance file (id, prompt, CLI version, date, size, sha256). Modes: `--dry-run` (prints prompts and the image count, calls nothing), `--only <id>`, `--max-images N` (the cap, because the plan allowance is the only limit), pacing between images, stop-and-resume on a limit or auth message (leaves the manifest status untouched and says when to retry), skip existing files unless `--force`. It refuses to run when it detects API-key auth, so it can never bill the API by accident. Tests use a fake `codex` on `PATH` (fixed PNG; limit message; malformed or missing output leaves no partial file). If the spike shows headless output fails, fall back to a guided manual step: print a numbered prompt list, the owner generates in the ChatGPT app, and an import script renames files by id and records provenance.
- [ ] [needs-owner] **Post-processing and review (M, after the generator):** crop to content, key a flat background to transparency, downscale with nearest-neighbour, quantise to a shared palette (Pillow as a tool dependency only); a contact sheet HTML per project showing each asset beside its prompt and status, where approving means setting the manifest status; a character-sheet mode (one image holding all frames of a character, then sliced) for consistency when single images drift.


## 3. Real work I can do without you

- [ ] [needs-owner] **Virtual keys survive a Postgres restore (S; spec 09):** run it as part of the spec 07 restore drill (section 4), then tick the spec 09 criterion.

## 4. Needs you at the machine

- [ ] **Save the restic password off this PC (XS, do this first):** copy the contents of `~/.config/restic/password` into a password manager. Without it the off-PC backup cannot be opened if this PC dies. Then open the saved entry on another device to check it is there.
- [ ] **Spec 01:** second run of the install scripts as a no-op (sudo).
- [ ] **Spec 06:** from a second LAN device, Grafana and the realm are unreachable; from a Windows browser, `grafana.localhost` and `realm.localhost` load.
- [ ] **Spec 07 (destructive or needs root):** live restore over running PVCs; fresh-cluster restore (second install); k3s datastore snapshot (root); `wsl --export`; observe a restic prune (needs about eight days of snapshots after 2026-11-16).

## 5. Spec 11: nightly specter improvement (built, merged, inert)

- [~] **Rehearse on the rehearsal repo** (`dsm0014/claude-specter-auto`): the first dry run passed (Mode A, 3 specs, nothing pushed). Still to do: a second dry run to confirm the two bug fixes, a live Mode A run (spec PR merges), Mode B (implementation PR), forced failure, `hermes pause`, one-PR-per-night.
- [ ] [needs-owner] **Register the cron entry paused** with `register-cron.sh --apply` (it now writes the wrapper under `/opt/data/scripts`, the only place `--script` accepts).
- [ ] [needs-owner] **Go live:** point `NIGHTLY_REPO` at the real repo, `hermes cron resume`, confirm the first night's audit and digest, then set the spec 11 index row to DONE.

## 6. Housekeeping

- [ ] [needs-owner] Decide whether to name the model instead of the alias `chat` (scored 40/40 vs 38/40 in one run of 5, and changes Hermes's system prompt; see `docs/history/hermes-tool-use.md`). Test on a real multi-step task first. Needs the LiteLLM key allowlist to permit the new name.

## 7. Proposed, not decided

- [ ] Revisit mesh-native egress (ambient waypoint plus ServiceEntry) instead of Squid when upstream ztunnel can deny unregistered destinations, or when mesh identity and telemetry on egress are wanted (options and triggers in `deploy/istio/egress/README.md`).

## Not planned (decided out of scope)

Browser MCP tools, a hostname egress allowlist for anything other than the spec 11 GitHub hosts, SearXNG, activating the CI secret scan, and a LiteLLM fail-fast shorter than the 180 s timeout. Section 2 amends the specs to say so.
