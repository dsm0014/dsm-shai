# Task List: Remaining Work

**As of 2026-12-10.** Only work still to do. Legend: `[ ]` not started, `[~]` started. Remove an item when it is done. Sizes: XS a few lines, S under an hour, M a session, L several sessions or needs you.

Markers: `[swarm]` = queued for the Hermes swarm (small, one named file; a local model writes it and Haiku steps in after two closed attempts; the repo maintainer merges what it opens); `[swarm-skill]` = the same, but Haiku writes it from the first attempt (for tasks the local model failed, and for code); `[needs-owner]` = not for the swarm (needs the cluster, a second device, a decision, a change to the swarm's own code, or a file too large for a worker). Section S is the swarm queue; the maintainer's `auto_queue` may add `[swarm]` to short tasks that name one to three small existing files.

## S. Swarm queue (small tasks the swarm does, one file each)

The swarm takes the first eligible task in file order and skips a task whose title says "after X" while a task titled X is still open; the maintainer merges its pull request before the next starts. Only the edited file is in backticks. The worker sees only that file and the Haiku reviewer sees only the diff and the task, so each task states every fact the file needs. The two runbooks failed three local attempts on 2026-12-08 (the reviewer could not confirm the make targets and found a TODO line); they now go to Haiku with the facts written in.

- [ ] [swarm] **Glossary definitions (S):** edit `docs/glossary.md`. Replace the definitions (the text after the colon) of these entries with the text given, keep every other entry as it is, and keep the list alphabetical. auto_queue: "Maintainer setting (per repository in repos.yaml) that lets a maintainer pull request add the [swarm] marker to short tasks naming one to three small existing files." Haiku wrapper: "claude-haiku.sh, the only way to call Claude Haiku: through the Claude Code CLI on the owner's subscription, from the Hermes pod only, with a daily call cap and a disabled kill switch." merge: "Maintainer mode that merges swarm pull requests the reviewer approves and make test passes." merge-and-run: "Maintainer mode that merges like merge and then starts the next repo-work task." observe: "Maintainer mode that only comments on swarm pull requests and never merges." realm: "The dsm-realm web page (namespace hermes, realm.localhost) that draws the swarm as villages, one per repository, and can send a few fixed commands through a spool the executor reads." repo maintainer: "The repo-maintainer CronJob (every 30 minutes) that reviews swarm pull requests with Haiku, runs make test, merges or closes them, and marks a task [needs-owner] after three closed attempts." [swarm]: "Task-list marker: the swarm may pick this task; a local model writes the file and Haiku steps in after two closed attempts." Then add one new entry in alphabetical place: "[swarm-skill]: Task-list marker like [swarm], but Haiku writes the file from the first attempt; [swarm-skill:NAME] also gives Haiku a claude-specter skill's text as instructions." Do not touch the "## Unlinked terms" section. Change nothing else.
- [ ] [swarm] **Glossary without the unlinked list (XS, after Glossary definitions):** edit `docs/glossary.md`: delete the whole "## Unlinked terms" section at the end of the file, its heading and every bullet under it (it repeats the term names above with no definitions). Change nothing else.

## 0a. Left over from the realm rollout (2026-12-10)

- [ ] [needs-owner] **Re-enrol the gpu-exporter (XS, needs you):** it sits at up=0 after a restart (not re-enrolled in the mesh), so the realm's river reads "GPU memory: unknown". Run `kubectl -n monitoring delete pod -l app.kubernetes.io/name=gpu-exporter`, then check that `up` for the exporter is 1 and the realm's river shows a level. The auto-mode classifier refused the delete for Claude.
- [ ] [needs-owner] **Hand-off audit events (M, swarm code):** the realm draws a lane mark when the audit has `{"event":"handoff","from","to","ts"}` records; the swarm writes none, so none appear live. Have the swarm write one when a step moves from the local model to Haiku. The swarm may not edit its own code, so this is a `/do-spec` or hand change with offline tests.
- [ ] [needs-owner] **Picker: "after X" matches its own title (XS, swarm code):** `pick_task.pick` skips a task while any open task's title starts with X, including the waiting task itself, so "Margin calculator tests (S, after Margin calculator)" could never run (etsy-fishing-shop, renamed 2026-12-10). Exclude the task's own line from `unfinished` and add a test.
- [ ] [needs-owner] **Open pull requests (XS):** #340 (mesh-enrolment parses pod fields with a bar so non-host pods are not skipped) and #332 (env-health flux) are open; the health timer runs mesh-enrolment from the /mnt/c working copy, so merge #340 between the :00 and :30 runs.
- [ ] [needs-owner] **Remove the leftover worktrees (XS):** `dsm-shai-realm-rollout`, `dsm-shai-realm-scrape` and `dsm-shai-realm-image-load` next to this checkout are merged; remove them with `git worktree remove`.

## 0. Swarms (specs 12, 13, 14)

Spec 13 is DONE (live-verified; the `swarm-example` cron entry is registered paused, resume it with `hermes cron resume 21b81355887d` when you want the nightly digest). Remaining:

- [ ] [needs-owner] **Ministral tool calls (S):** after an Ollama upgrade, test whether `ministral-3:14b` returns structured tool calls on its own; if so delete `deploy/litellm/ministral_tools.py` and its config lines and set Hermes `streaming` back to true.
- [ ] [needs-owner] **Hermes tool-use score on Ministral (S):** run the Hermes replay (`scripts/bench-hermes-tools.py`) against `ministral-3:14b` and record it next to the earlier qwen3.5:9b score in `deploy/hermes/README.md`.
- [~] **Spec 16 (repo maintainer):** deployed in `observe` mode as the CronJob `repo-maintainer` (every 30 minutes, comments once per PR head, never merges). To let it merge good swarm PRs, change `mode: observe` to `merge` (or `merge-and-run`) in `deploy/hermes/jobs/repo-maintainer/repos.yaml` in a reviewed PR; enable branch protection on `main` first. Open: a live merge-mode run, the CronJob's first scheduled pass, the `[needs-owner]` path live.
- [ ] [needs-owner] **Nightly and swarm cron (S):** Hermes cron scripts cannot get `GITHUB_TOKEN` (stripped by design), so the paused `swarm-repo-work` and the nightly specter entries would fail with a 401 when resumed. Move them to CronJobs like the maintainer (see `deploy/hermes/maintainer-cronjob.yaml`).
- [ ] [needs-owner] **Close spec 12 (S, needs you):** the console check is confirmed (owner, 2026-11-19). Remaining: one `vision` request through LiteLLM with the Open WebUI key (I will not use the master key). Then set spec 12 DONE.
- [~] **Spec 14 (autonomous repo work):** built, live-verified on this repo, cron entry registered paused. Open: flip `SWARM_REPO_WORK` to 1 in `swarm-env` when you want it unattended; check `skipped: pr open` and `make swarm-plan TASK=repo-work` live the next time a `[swarm]` task is queued; the rehearsal-repo run was skipped. Queue a task by adding `[swarm]` and a backticked file path (small files only, under 24000 characters).
- [ ] [needs-owner] **Hermes-native replacements (M; from `docs/hermes-features-audit.md`):** replace the `register-cron.sh` generators for `swarm-example` and `swarm-template` with the documented `hermes cron create --script ... --no-agent --paused` command in `deploy/hermes/README.md`, and move the `digest.log` delivery to Hermes cron `deliver` to a chat platform once Discord (spec 15) exists. Keep the offline tests passing.

## 0b. Spec 15: Discord, swarm commands, Haiku web research

Egress (two Squid listeners) and the wrapper's research mode are written and tested offline. Do these in order.

- [ ] [needs-owner] **Needs you (S):** create the Discord application and bot (Message Content Intent on, Server Members Intent off), invite it to a private server, give me the token, your user ID and the channel ID through `sops`; I never see them in plaintext in the repo.
- [ ] [needs-owner] **`quick_commands` test (S):** on a throwaway command, find out whether the LLM is bypassed, how arguments and stdout and the exit code behave, the timeout and working directory, and whether a non-admin is blocked.
- [ ] [needs-owner] **Build with `/do-spec` (L):** the `hermes-discord` secret, gateway config (`discord_admin` off, allowlists), `swarm-chat.sh` with offline tests, the digest cron script copied into `HERMES_HOME/scripts`, README, then the live criteria.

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

- [ ] [needs-owner] **Alert fire tests (S to M; spec 06):** VRAM above a lowered threshold, a crash-looping test pod, PVC fill. Tick the criterion only if all three fire.
- [ ] [needs-owner] **Virtual keys survive a Postgres restore (S; spec 09):** run it as part of the spec 07 restore drill (section 4), then tick the spec 09 criterion.

## 4. Needs you at the machine

- [ ] **Spec 01:** second run of the install scripts as a no-op (sudo); `deploy/README.md` bootstrap order.
- [ ] **Specs 05 and 06:** from a second LAN device, Open WebUI and Grafana are unreachable; from a Windows browser, `open-webui.localhost` and Grafana load.
- [ ] **Spec 07 (destructive or needs root):** live restore over running PVCs; fresh-cluster restore (second install); k3s datastore snapshot (root); `wsl --export`; observe a restic prune (needs about eight days of snapshots after 2026-11-16).

## 5. Spec 11: nightly specter improvement (built, merged, inert)

- [~] **Rehearse on the rehearsal repo** (`dsm0014/claude-specter-auto`): the first dry run passed (Mode A, 3 specs, nothing pushed). Still to do: a second dry run to confirm the two bug fixes, a live Mode A run (spec PR merges), Mode B (implementation PR), forced failure, `hermes pause`, one-PR-per-night.
- [ ] [needs-owner] **Register the cron entry paused** with `register-cron.sh --apply` (it now writes the wrapper under `/opt/data/scripts`, the only place `--script` accepts).
- [ ] [needs-owner] **Go live:** point `NIGHTLY_REPO` at the real repo, `hermes cron resume`, confirm the first night's audit and digest, then set the spec 11 index row to DONE.

## 6. Housekeeping

- [ ] [needs-owner] Trim `docs/architecture.md` to a real one-pager (the diagram is fixed and the host RAM row already says WSL exposes about 15 GB by default): it is 278 lines, so deciding what to cut is yours.
- [ ] [needs-owner] Decide whether to name the model instead of the alias `chat` (scored 40/40 vs 38/40 in one run of 5, and changes Hermes's system prompt; see `deploy/hermes/README.md`). Test on a real multi-step task first. Needs the LiteLLM key allowlist to permit the new name.

## 7. Proposed, not decided

- [ ] Revisit mesh-native egress (ambient waypoint plus ServiceEntry) instead of Squid when upstream ztunnel can deny unregistered destinations, or when mesh identity and telemetry on egress are wanted (options and triggers in `deploy/istio/egress/README.md`).

## Not planned (decided out of scope)

Browser MCP tools, a hostname egress allowlist for anything other than the spec 11 GitHub hosts, SearXNG, activating the CI secret scan, and a LiteLLM fail-fast shorter than the 180 s timeout. Section 2 amends the specs to say so.
