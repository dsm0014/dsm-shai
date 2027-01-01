# Spec 27 — Healing and Audits

**Status:** IN PROGRESS (part A, the watchdog and its repairs, is built and tested; it ships in report-only mode)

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

- `scripts/pause-all.sh` is the `/pause` command. It sets Hermes's own emergency stop in all three instances, stops delegated tasks that are running (the emergency stop does not touch them), ends running swarm, maintainer and env-health processes and automated Claude runs, and turns off every later audit, test, diagnosis and automatic repair.
- Backups, the heartbeat, the watchdog's checks and alerts go on. So do the owner's own Claude sessions, and a chat turn that is already being answered.
- `scripts/pause-all.sh --resume` puts back what was there: a Hermes that was stopped before the pause, or that somebody else stopped after it, stays stopped. There is no resume command in the chat, because a paused Hermes may not be able to answer. `/pause off` in the private chat lifts only that instance.
- The CronJobs are not suspended, because Flux would undo that. They start, see the emergency stop, and end.
- In `hermes-next` only the stop switch is used. Its sessions are not read.

### One repairer
| Checker | Until now | From this spec |
|---|---|---|
| `scripts/swarm-health.sh` (host, 30 min) | deleted up to 3 unenrolled pods by itself | repairs nothing, whatever the switch says; removed with the swarm in phase 6 |
| `env-health` (cluster, 2 h) | opens a pull request, never changes the cluster | unchanged; removal proposed in phase 6 |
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
- [ ] The timer has run for a clean period in report-only mode, and then `HEAL_MODE=auto` is set.
- [ ] `/fix` answers from the chat.
- [ ] An alert arrives on the owner's Telegram. (Needs the bot.)
