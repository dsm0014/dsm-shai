# Spec 23 — Safety Net: Off-PC Backup and Alerts

**Status:** IN PROGRESS (part A built and tested 2027-01-01; part B, alerts, follows in its own pull request)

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

## Acceptance Criteria

- [x] New snapshots reach the bucket, and retention runs there. (2027-01-01: one new snapshot copied, 91 in total.)
- [x] A restore from the bucket works. (2027-01-01: 9 files over 7 tags restored in 28 s; 5 archives and the Postgres dump read; every checksum equal to the local repository.)
- [x] The age key restored from the bucket decrypts the Secrets in git. (2027-01-01: two files tried.)
- [x] A failed copy exits non-zero, sends a message and leaves the local success in place. (Offline test with a fake kubectl.)
- [ ] A scheduled nightly run copies its snapshots. (First one after the merge.)
- [ ] The monthly timer has run the drill.
- [ ] The restic password is stored somewhere other than this PC and DigitalOcean. (Owner.)
