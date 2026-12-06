# Task List: Remaining Work

**As of 2026-12-06.** Only work still to do. Legend: `[ ]` not started, `[~]` started. Remove an item when it is done. Sizes: S under an hour, M a session, L several sessions or needs you.

Markers: `[swarm]` = queued for the Hermes swarm (small, one named file; the repo maintainer merges what it opens); `[needs-owner]` = not for the swarm (needs the cluster, a second device, a decision, or a file too large for a worker). Section S is the swarm queue; the maintainer's `auto_queue` may add `[swarm]` to short tasks that name one to three small existing files.

## P. Priority (from Hermes's own state, 2026-11-25)

Ordered by what the Hermes state database shows going wrong or being asked for. Work top to bottom.


## S. Swarm queue (small tasks the swarm does, one file each)

Order matters only where a task says "after"; the swarm takes the first queued task and the maintainer merges its pull request before the next starts. Only the edited file is in backticks.

- [ ] [swarm] **Root README (S):** rewrite `README.md` (now three lines) as a one-page overview: what dsm-shai is (a local autonomous AI stack on k3s in WSL2: Ollama inference, OpenViking agent memory, Hermes Agent, LiteLLM gateway, Istio ambient mesh, Flux GitOps, Open WebUI, Prometheus and Grafana); the hardware it targets (one RTX 4080 with 16 GB VRAM, everything local, the one Haiku exception); how work gets done (specs in the specs folder driven by `/new-spec` and `/do-spec`, the task list in .specter/tasklist.md, the Hermes swarm and the repo maintainer opening and merging pull requests); the commands `make test` and `make help`; and links to docs/architecture.md, docs/ci-checks.md, docs/restore.md, CLAUDE.md and specs/00-index.md. Keep every existing link. Use relative markdown links that point to files that exist, and no ASCII box drawings.
- [ ] [swarm] **Tracking a repository (S):** create the new file `docs/tracking-a-repo.md`, a runbook for adding a repository to the swarm: the repo needs a task list at .specter/tasklist.md with the marker legend; add it to SWARM_ALLOWED_REPOS in the swarm-env ConfigMap and MAINT_ALLOWED_REPOS in the maintainer-env ConfigMap, both in deploy/hermes/kustomization.yaml; add a section to deploy/hermes/jobs/repo-maintainer/repos.yaml with a mode (observe, merge, merge-and-run) and caps; the maintainer runs make test on each pull request head, or reports no test command; start with a low merges-per-day cap; enable branch protection on main first; to stop, remove the repo from both allowlists. List the three repositories tracked now (dsm0014/dsm-shai, dsm0014/dsm-realm, dsm0014/claude-specter) with their modes. Relative links only, to files that exist.
- [ ] [swarm] **Writing swarm tasks (S):** create the new file `docs/writing-swarm-tasks.md`, a guide for whoever writes tasks the swarm will pick: the `[swarm]` and `[needs-owner]` markers and the headings the picker skips; a task must name its target file in backticks and only that file, because every backticked path becomes an allowed path; the file must be under 24000 characters so a worker can see it whole, and a change that deletes more than half of it or keeps under 70 percent of it is refused; at most six files and 300 changed lines; paths the swarm may never edit (the CI and workflow directories, secrets, CLAUDE.md, the task list itself, the swarm's own code); one open swarm pull request at a time; write the exact acceptance check in the task (a command that must exit 0); examples of one good and one bad task line. Relative links only, to files that exist.

- [ ] [swarm] **Swarm operations runbook (S):** create the new file `docs/swarm-operations.md`, a one-page runbook: see what the swarm and the maintainer are doing (`make swarm-status`, `make maint-status`), run or plan one task (`make swarm-plan`, `make swarm-run`), stop (`make swarm-stop`, `make maint-suspend`, and `make hermes-pause` with REASON as the emergency stop, `make hermes-resume` to lift it, `make maint-resume`), the kill switches (SWARM_REPO_WORK in the swarm-env ConfigMap, a repo's mode in the maintainer's repos.yaml, removing a repo from the allowlists), where the audit and digest live, and what a failed or closed swarm pull request means (never force-pushed; the maintainer marks a repeatedly failing task [needs-owner]). Relative links only, to files that exist.
- [ ] [swarm] **Glossary (S):** create the new file `docs/glossary.md`: alphabetical one-line definitions of the terms used across the specs and task list (swarm, worker, orchestrator, Haiku wrapper, repo-work, repo maintainer, observe, merge, merge-and-run, auto_queue, [swarm], [needs-owner], Hermes, OpenViking, LiteLLM, ambient mesh, Flux, SOPS, Squid egress proxy, realm), each linking to the spec that defines it. Relative links only, to files that exist.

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
