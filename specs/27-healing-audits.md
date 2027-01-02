# Spec 27 — Healing and Audits

**Status:** IN PROGRESS (everything runs, and automatic repairs are on since 2027-01-02; open: the Telegram bot, and the four real faults live)

## Purpose

Phase 5 of the redesign approved on 2027-01-01. Scripts do the checking, Claude does the diagnosing, and something outside the PC notices if all of it stops. Extends specs 23, 24 and 26. How to install and switch: `scripts/systemd/README.md`.

## Behavior

### Part A: watchdog and repairs

- `scripts/healing/watchdog.py` runs every 5 minutes from a systemd user timer and uses no model. It checks the cluster API, services, CronJobs, Flux, mesh enrolment, the egress proxy, the model, disks, the graphics card, Remote Control, Telegram, the heartbeat, the age of both backups and of the restore drill.
- A result is `ok`, `broken`, `not_configured` (the owner has not set it up; never an alert), `off` (on purpose), `starting` or `unknown` (the check could not run; an alert only after 30 minutes).
- A fault counts when two passes in a row see it. One cause gives one message per pass. A fault that stays is repeated once a day.
- **Repairs**: restart a service on a fixed list, unload the model (the second attempt restarts its server), re-sync Flux. At most two automatic attempts per fault in six hours, also when the fault goes away and comes back in between. Then an alert.
- **Never**: deleting, scaling, suspending, or touching data, secrets, permissions or network rules. A stuck job is reported with the command that clears it, because clearing it means deleting it.
- **No restart while** a backup or restore drill runs, a model trial runs, the PC has just started, or autonomous work is paused. During a backup the cluster's faults are not counted, because the backup stops services.
- **The switch** is `HEAL_MODE=auto` in `~/.config/dsm-shai/healing.env`. Without it the watchdog only reports what it would do.
- `scripts/heal.sh --now` is the `/fix` command: one look, one repair per fault, an answer. It works without the switch, because the owner asked. At most four repairs per fault in six hours, automatic ones included.
- `hermes-next` is the owner's private chat. Nothing in this spec reads its data or logs or sends it a prompt; only whether its pod is ready is checked. It may be restarted like the others.
- When the watchdog stops, `scripts/heartbeat.sh` stops too, so the outside monitor speaks.

### Part B: pause

- `scripts/pause-all.sh` is the `/pause` command. It sets Hermes's own emergency stop in all three instances, stops delegated tasks that are running (the emergency stop does not touch them), ends running maintainer passes and automated Claude runs, and turns off every later audit, test, diagnosis and automatic repair.
- Backups, the heartbeat, the watchdog's checks and alerts go on. So do the owner's own Claude sessions, and a chat turn that is already being answered.
- `scripts/pause-all.sh --resume` puts back what was there: a Hermes that was stopped before the pause, or that somebody else stopped after it, stays stopped. There is no resume command in the chat, because a paused Hermes may not be able to answer. `/pause off` in the private chat lifts only that instance.
- The CronJobs are not suspended, because Flux would undo that. They start, see the emergency stop, and end.
- In `hermes-next` only the stop switch is used. Its sessions are not read.

### Part C: capped Claude runs, diagnosis, audits, tests

**One wrapper.** `scripts/claude-run.sh` is the only way that a script on this PC starts Claude.
- 3 runs a day, at most 2 of them audits, so one is always left for a repair. One run at a time. It refuses while work is paused.
- Claude gets the tools Read, Glob and Grep for one folder, and Edit and Write only for a diagnosis. No shell, network, cluster, plugins, hooks, memory or CLAUDE.md. Flags: `--restricted --safe-mode --strict-mcp-config --tools <list>`. No flag that skips permission checks.
- `claude-runs.jsonl` records the start and end of each run, with its cost figure. The plan-use audit and the digest read it.
- `claude -p` uses the plan login from `claude /login`. An `ANTHROPIC_API_KEY` in the environment would win over it, so the wrapper passes no keys on. `--bare` ignores the plan login and needs an API key. Anthropic's documentation says `--bare` will become the default for `-p` in a future release; then these runs stop working, and the failure is reported.
- The jobs in the live Hermes pod (the repo maintainer) have their own wrapper (`claude-haiku.sh`) and their own daily cap. They are **not** part of the 3. The audit shows their count.

**Diagnosis.** When the two repairs did not help, `HEAL_MODE=auto` is set and nothing is paused, the watchdog starts `diagnose.py` (at most once a day per fault).
- The script, not Claude, reads the cluster, redacts what it read and puts it into a new worktree. Claude (Opus) reads that as data.
- Collected: status, events, disk, memory, and the logs of the Flux controllers. Never collected: anything of `hermes-next`, and logs of services that can quote a chat or show visited sites.
- The script checks the change: existing `deploy/**.yaml` files only, at most 4 files and 120 lines, no secrets, permissions, policies, namespaces, Flux files, security settings or addresses, and the repository's checks pass. Then it opens a pull request on a `diagnosis/` branch, which no automation merges. Anything else is refused and the worktree is kept.
- The explanation goes to Telegram and to `~/.local/state/dsm-shai/diagnoses/`, not into the pull request, because this repository is public.

**Scheduled jobs.** `job.py` runs the audits, the full test and the drill (times in `scripts/systemd/README.md`) and records a start and an end. The watchdog reports a job that failed, never ended or did not run, all in the same way.

**Fire drill.** Two canaries that do nothing: a user service and the deployment `ops/canary`. The drill breaks both, and the real watchdog must repair them and send the message. The canaries are repaired in report-only mode too. This proves the machinery, not the repair of Hermes, the model, the proxy or Remote Control.

**Independent review.** Prompt and setup steps are in `docs/independent-review.md`. The owner creates it.

### Part D: morning digest

`digest.py` sends one message a day at 07:32 through `scripts/notify.sh`, without a model. What is broken comes first; then the pause, repairs, backup ages, jobs, automated Claude runs against the cap, the calls of the live Hermes jobs, pull requests, the end of the Claude login, and what is not set up. It holds counts and status only, never a chat or a task.

### One repairer
| Checker | Until now | From this spec |
|---|---|---|
| `scripts/swarm-health.sh` (host, 30 min) | deleted up to 3 unenrolled pods by itself | removed (spec 28 step 2) |
| `env-health` (cluster, 2 h) | opens a pull request, never changes the cluster | removed (spec 28 step 2); the watchdog took over its calls through the mesh and its look at the stop files |
| watchdog | | the only part that repairs |

### The mesh fault of December 22 was a false alarm
The host check reported 6 pods outside the mesh for 10 days. It searched ztunnel's log for `pod received, starting proxy`, and that log had rotated. ztunnel's own config dump (`workloadState`) lists the pods that it runs a proxy for. On 2027-01-01 it had all 15 pods that belong there as `Up`, including the 5 that the old check still called unenrolled. `scripts/healing/mesh.py` now reads that dump.

The old check could have done harm: with 3 or fewer pods on its false list, it would have deleted them, Postgres among them.

## Acceptance Criteria

Part A, tested 2027-01-01:
- [x] All checks run against the live system in about 2 s: 17 fine, 2 not configured (Telegram, heartbeat), 0 broken.
- [x] The enrolment check agrees with ztunnel's own list, and reports a changed dump format as "cannot check".
- [x] On fakes: a dead Hermes, a stuck model, a blocked proxy and a stopped Remote Control are each confirmed, repaired and reported; when the repair does not help there are two attempts and one alert.
- [x] On fakes: nothing is restarted during a backup, a trial or a pause; a repair name that is not on the list is refused.
- [x] Live: `restart hermes/hermes-next` was ready again in 20 s, and Flux kept the restart (it undoes one made with kubectl's own field manager). Live: both Flux re-syncs.
- [x] Pause, offline, running the in-pod code for real: resume restores a stop that was there before, a second pause does not forget it, a part that cannot be reached is named and finished later.
- [x] Pause, live on `hermes-tasks` only (2027-01-01): about 2 s; new tasks are refused; resume restores it; a stop set by hand before the pause is still there after the resume.
- [ ] Pause, live: a delegated task that is running stops. Waits for a moment when the model trial does not need the GPU.
- [ ] `/pause` from the chat, on everything. (Owner, or the coordinator at a quiet moment: it also stops the live Hermes.)
- [x] Claude's limits, live (2027-01-01, Claude Code 2.1.358): on the plan login with no key in the environment, it could read and write its folder, and was refused `/etc/hostname` and a file outside. It had exactly the 5 file tools, and ignored the folder's CLAUDE.md.
- [x] One real diagnosis, live, for an invented fault: 22 s, and it said correctly that nothing was broken and proposed no change.
- [x] On a fake Claude: the cap, the reserved repair run, refusal while paused, a run that hangs, and six kinds of forbidden change that are not proposed.
- [x] Security and plan-use audits, live and read-only. All 18 kustomizations were equal to git, and a changed test copy was reported as drift.
- [x] The digest, composed live from real state. Without the bot it goes to the log only.
- [ ] The digest arrives on the owner's Telegram. (Needs the bot.)
- [x] The full test, live: Hermes did the task in 50 s. 2027-01-01. The memory part is a separate box below.
- [x] The fire drill, live: both canaries were found broken and repaired in 24 minutes. 2027-01-01.
- [ ] The drill's message arrives on the owner's Telegram. (Needs the bot.)
- [ ] The memory audit. Written against the relay of spec 24, never run against it.
- [x] The memory part of the full test, live: a fact told to the live Hermes was found from the Claude side. 2027-01-02. It asked `hermes-tasks` before, which has no memory on purpose.
- [ ] The phase 5 gate: a dead Hermes, a stuck model, a blocked proxy and a stopped Remote Control, live. Passed on fakes only.
- [x] `HEAL_MODE=auto` is set. 2027-01-02, by the owner's decision, before the planned clean week. Until then the log held no false alarm; it had acted only on the canaries of the drill.
- [ ] `/fix` answers from the chat.
- [ ] An alert arrives on the owner's Telegram. (Needs the bot.)
