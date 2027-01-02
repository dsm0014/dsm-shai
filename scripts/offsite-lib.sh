#!/usr/bin/env bash
# Shared by backup.sh, offsite.sh and restore-drill.sh (spec 23). Source this file; do not execute it.
LOCAL_REPO="${RESTIC_REPOSITORY:-/mnt/c/Users/danth/Backups/dsm-shai/restic}"
PWFILE="${RESTIC_PASSWORD_FILE:-$HOME/.config/restic/password}"
RESTIC="${RESTIC:-$HOME/.local/bin/restic}"
SPACES_ENV="${SPACES_ENV:-$HOME/.config/restic/spaces.env}"
STATUS_DIR="${STATUS_DIR:-$HOME/.local/state/dsm-shai}"
NOTIFY="${NOTIFY:-$(dirname "${BASH_SOURCE[0]}")/notify.sh}"
RETENTION=(--keep-daily 7 --keep-weekly 4 --keep-monthly 3 --keep-tag v1.0.0)   # local and off-PC repositories use the same policy
mkdir -p "$STATUS_DIR"

log() { echo "$(date -Is) $*"; }
spaces_value() { sed -n "s/^$1=//p" "$SPACES_ENV" | tail -1 | tr -d "\"'\r"; }
count_json() { python3 -I -c 'import json,sys; print(len(json.load(sys.stdin)))'; }

offsite_configured() {
  [ -r "$SPACES_ENV" ] && [ -n "$(spaces_value RESTIC_OFFSITE_REPOSITORY)" ] &&
    [ -n "$(spaces_value AWS_ACCESS_KEY_ID)" ] && [ -n "$(spaces_value AWS_SECRET_ACCESS_KEY)" ]
}

# One restic process at a time against the bucket: parallel ones remove each other's locks and log errors.
offsite_lock() { exec 9> "$STATUS_DIR/offsite.lock"; flock -w 1800 9; }

# restic against the off-PC repository. Credentials travel in the environment of this one process, never in arguments,
# and the repository address is removed from messages.
offsite_restic() (
  repo="$(spaces_value RESTIC_OFFSITE_REPOSITORY)"
  AWS_ACCESS_KEY_ID="$(spaces_value AWS_ACCESS_KEY_ID)"; AWS_SECRET_ACCESS_KEY="$(spaces_value AWS_SECRET_ACCESS_KEY)"
  export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY RESTIC_REPOSITORY="$repo" RESTIC_PASSWORD_FILE="$PWFILE"
  bucket="${repo#s3:}"; bucket="${bucket#https://}"
  "$RESTIC" "$@" 9>&- 2> >(while IFS= read -r line; do
    line="${line//"$repo"/<offsite>}"; printf '%s\n' "${line//"$bucket"/<offsite>}"; done >&2)
)
