#!/usr/bin/env bash
# Off-PC backup (spec 23): copy new snapshots from the local restic repository to the private bucket, then apply the same
# retention there. Touches no workload, so it is safe to run at any time. scripts/backup.sh runs it after the local backup.
# Settings: ~/.config/restic/spaces.env (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, RESTIC_OFFSITE_REPOSITORY; mode 600).
# Exit 0 = copied, or skipped because that file is missing. Exit 1 = failed (also sent with notify.sh).
# State in ~/.local/state/dsm-shai: offsite-last-success (time), offsite-last-result ("ok|failed|skipped <time> <detail>").
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=offsite-lib.sh
source "$HERE/offsite-lib.sh"

result() { printf '%s %s %s\n' "$1" "$(date -Is)" "$2" > "$STATUS_DIR/offsite-last-result"; }
step="starting"
on_exit() {
  local rc=$?
  [ "$rc" -ne 0 ] || return 0
  log "ERROR: off-PC backup failed while $step; the local backup is not affected"
  result failed "$step"
  bash "$NOTIFY" critical "Off-PC backup failed" "Failed while $step. The local backup is not affected. See: journalctl --user -u dsm-shai-backup" || true
  exit 1
}

if ! offsite_configured; then
  log "off-PC backup SKIPPED: $SPACES_ENV is missing or incomplete, so the only backup is on this PC"
  result skipped "not configured"
  exit 0
fi
trap on_exit EXIT
step="waiting for another off-PC restic run"; offsite_lock
step="removing stale locks";       offsite_restic unlock
step="copying snapshots"
before=$(offsite_restic snapshots --json | count_json)
RESTIC_FROM_REPOSITORY="$LOCAL_REPO" RESTIC_FROM_PASSWORD_FILE="$PWFILE" offsite_restic copy --quiet
after=$(offsite_restic snapshots --json | count_json)
log "off-PC copy: $((after - before)) new snapshots, $after in total"
step="applying retention";         offsite_restic forget "${RETENTION[@]}" --prune --quiet
date -Is > "$STATUS_DIR/offsite-last-success"
result ok "$((after - before)) new snapshots"
log "off-PC backup complete"
