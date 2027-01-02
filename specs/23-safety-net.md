# Spec 23 — Safety Net: Off-PC Backup and Alerts

**Status:** IN PROGRESS (built and tested offline 2027-01-01; alerts are inert until the owner creates the Telegram bot and the outside monitor)

## Purpose

One failed SSD must not take both the data and its backup, and a fault must reach the owner. Extends specs 06 and 07.

## Behavior

**Part A: off-PC backup**

- `scripts/backup.sh` ends by running `scripts/offsite.sh`, which copies the new snapshots to a private, versioned object storage bucket with `restic copy` and applies the same retention there.
- Local and off-PC results are recorded separately in `~/.local/state/dsm-shai/`: `last-success` (local), `offsite-last-success` and `offsite-last-result`. A failed copy never marks the local backup failed. It exits 3 and calls `scripts/notify.sh`. A failed local backup exits 1 and calls it too.
- Settings are in `~/.config/restic/spaces.env` (mode 600), outside git. Without that file the copy is skipped and says so. Credentials go to restic in its environment, never in arguments, and the repository address is removed from restic's messages.
- Only one restic process at a time uses the bucket (a file lock).
- `scripts/restore-drill.sh` runs monthly. It restores the newest off-PC snapshot of each tag and file to a private temp dir, reads every archive, compares SHA-256 with the local repository, removes the temp dir and writes `restore-drill-last-success` and `restore-drill-last-result`. It fails if the off-PC copy lacks a tag or trails the local one by more than 26 hours.
- `docs/restore.md` covers recovery when the PC is gone. That needs the restic password and a DigitalOcean login, nothing else from the old PC.
- `scripts/notify.sh <info|warn|critical> <title> [body]` sends a Telegram message from the host. Without `~/.config/dsm-shai/telegram.env` it logs the message, prints "telegram not configured" and exits 0.

**Part B: alerts**

- Alertmanager is on and sends straight to Telegram, not through Hermes or the Squid proxy. Its bot token and chat id come from an optional Secret: without it Alertmanager is Ready, no Flux stage fails, and delivery starts when the Secret appears, without a restart.
- Alertmanager may reach cluster DNS and Telegram's address block on 443, nothing else. Only Prometheus may call it.
- `scripts/setup-telegram.sh` is the owner's one step. It asks for the token without showing it, accepts only the private chat that sends a one-time code, writes the host file, sends a test message, and opens a pull request with the SOPS ciphertext. The same pull request sets up the private Hermes chat (spec 26).
- `scripts/heartbeat.sh` calls an outside monitor every minute, so silence is noticed even when the PC is off. `scripts/setup-heartbeat.sh` stores its address. Both are inert until then.
- A failed CronJob alerts only while it is broken: its newest failure is later than its last success. Finished Jobs are removed after 2 days. There is no "swarm stale" alert, because a swarm with no eligible task is idle, not broken.

### The 16 alerts firing on 2027-01-01

| Alerts | Cause | Change |
|---|---|---|
| 10 `KubeJobFailed`: 5 `openviking-extraction-watch`, 3 `litellm-key-reconcile`, 2 `repo-maintainer` | **A real 11-day outage.** From the restart on 2026-12-11 01:30 until ztunnel was recreated on 2026-12-22 09:57, connections through the mesh were reset. The maintainer failed on all four repositories every 15 minutes (384 failures a day), and OpenViking lost about 354 memory extractions a day. The alerts fired and nobody was told | Delivery is the fix. Rule and Job lifetime for the leftovers |
| 1 `KubeJobFailed`, `repo-maintainer` of 2026-12-24 | GitHub closed one connection; the next run passed | Rule and Job lifetime |
| 2 `KubeJobFailed`, `ollama-embed-pin` | The runs of 2026-12-08 and 2026-12-09; logs are gone. The first was 3 minutes before a restart | Rule and Job lifetime |
| `SwarmStale` | The swarm has no eligible task | Rule removed; `MaintainerStale` covers real faults (the swarm itself was removed in spec 28 step 2) |
| `PrometheusNotConnectedToAlertmanagers` | Alertmanager was off | Alertmanager is on |
| `Watchdog` | Always fires by design | Not sent |

## Acceptance Criteria

- [x] New snapshots reach the bucket, and retention runs there. (2027-01-01: one new snapshot copied, 91 in total.)
- [x] A restore from the bucket works. (2027-01-01: 9 files over 7 tags restored in 28 s; 5 archives and the Postgres dump read; every checksum equal to the local repository.)
- [x] The age key restored from the bucket decrypts the Secrets in git. (2027-01-01: two files tried.)
- [x] A failed copy exits non-zero, sends a message and leaves the local success in place. (Offline test with a fake kubectl.)
- [ ] A scheduled nightly run copies its snapshots. (First one after the merge.)
- [ ] The monthly timer has run the drill.
- [ ] The restic password is stored somewhere other than this PC and DigitalOcean. (Owner.)
- [x] With the shipped configuration, Alertmanager 0.35.0 is ready without the Secret and delivers once the files appear, without a restart. (2027-01-01, on the host against a fake Telegram.)
- [x] `setup-telegram.sh` and `setup-heartbeat.sh` work against fake servers and never print the token or the address. (Offline tests, and one rehearsal of the pull request step with a local git remote.)
- [x] `CronJobFailing` fires for a broken or never successful CronJob and clears on success. (`promtool test rules`; against the live data on 2027-01-01 it returns nothing.)
- [ ] Alertmanager runs in the cluster, Prometheus is connected to it, and it can open a connection to `api.telegram.org` and to nothing else outside.
- [ ] The owner receives a test alert from the host and from Alertmanager. (Needs the bot.)
- [ ] The outside monitor reports a missing heartbeat. (Needs the owner's account.)
