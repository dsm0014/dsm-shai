#!/usr/bin/env bash
# Restore drill (spec 23): prove that the off-PC backup can be read back. Changes nothing in the cluster or in either repository.
# For the newest off-PC snapshot of each tag and file: restore it to a private temp dir, read it all (tar -t, pg_restore -l),
# compare its SHA-256 with the same snapshot in the local repository, then remove the temp dir.
# Usage: scripts/restore-drill.sh [--offsite-only]   (--offsite-only: no local repository, for example on a new PC)
# Exit 0 = passed, or skipped because ~/.config/restic/spaces.env is missing. Exit 1 = failed (also sent with notify.sh).
# State in ~/.local/state/dsm-shai: restore-drill-last-success (time), restore-drill-last-result ("ok|failed|skipped <time> <detail>").
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=offsite-lib.sh
source "$HERE/offsite-lib.sh"
KUBECTL="${KUBECTL:-kubectl}"
LOCAL=1; [ "${1:-}" != "--offsite-only" ] || LOCAL=0
MAX_LAG_H="${MAX_LAG_H:-26}"   # the off-PC copy may trail the local backup by one nightly run

result() { printf '%s %s %s\n' "$1" "$(date -Is)" "$2" > "$STATUS_DIR/restore-drill-last-result"; }
if ! offsite_configured; then
  log "restore drill SKIPPED: $SPACES_ENV is missing or incomplete"; result skipped "not configured"; exit 0
fi

umask 077
TMP=""; problems=(); step="starting"
bad() { log "FAIL  $*"; problems+=("$*"); }
on_exit() {
  local rc=$?
  if [ -n "$TMP" ]; then rm -rf -- "$TMP"; fi
  [ "$rc" -ne 0 ] || return 0
  [ "${#problems[@]}" -gt 0 ] || problems=("stopped while $step")
  local detail; detail="$(printf '%s; ' "${problems[@]}")"
  log "ERROR: restore drill failed: $detail"
  result failed "$detail"
  bash "$NOTIFY" critical "Restore drill failed" "The off-PC backup may not be usable. $detail" || true
  exit 1
}
trap on_exit EXIT
TMP="$(mktemp -d "${TMPDIR:-/tmp}/dsm-restore-drill.XXXXXXXX")"

step="waiting for another off-PC restic run"; offsite_lock
step="checking the off-PC repository structure"; offsite_restic check --quiet
step="listing off-PC snapshots"; offsite_restic snapshots --json > "$TMP/offsite.json"
if [ "$LOCAL" = 1 ]; then
  step="listing local snapshots"
  "$RESTIC" --repo "$LOCAL_REPO" --password-file "$PWFILE" --no-lock snapshots --json > "$TMP/local.json"
else
  echo '[]' > "$TMP/local.json"
fi

# One line per tag and file: tag, path, off-PC snapshot id, matching local id ("-" = none), problem ("-" = none).
step="choosing snapshots"
python3 -I - "$TMP/offsite.json" "$TMP/local.json" "$MAX_LAG_H" > "$TMP/plan" <<'PY'
import json, re, sys
from datetime import datetime
def newest(path):
    out = {}
    for s in json.load(open(path)):
        for p in s["paths"]:
            k = ((s.get("tags") or ["-"])[0], p)
            # nanoseconds are more than Python 3.11 parses
            s["t"] = datetime.fromisoformat(re.sub(r"\.\d+", "", s["time"]))
            if k not in out or s["t"] > out[k]["t"]:
                out[k] = s
    return out
off, loc = newest(sys.argv[1]), newest(sys.argv[2])
ids = {s["id"] for s in json.load(open(sys.argv[2]))}
for k in sorted(set(off) | set(loc)):
    o, l = off.get(k), loc.get(k)
    problem = "-"
    if not o:
        problem = "missing off the PC"
    elif l and (l["t"] - o["t"]).total_seconds() > float(sys.argv[3]) * 3600:
        problem = f"off-PC copy is from {o['t']:%Y-%m-%d}, local from {l['t']:%Y-%m-%d}"
    src = (o or {}).get("original", "-")
    print(*k, o["id"] if o else "-", src if src in ids else "-", problem, sep="\t")
PY
[ -s "$TMP/plan" ] || { bad "the off-PC repository has no snapshots"; exit 1; }

pg_readable() {  # the dump's table of contents, with whichever tool is at hand
  if command -v pg_restore >/dev/null; then how="pg_restore -l"; pg_restore -l "$1" > "$TMP/list"; return; fi
  # The remote side must read all input: kubectl hangs when the command ends before its input does.
  if timeout 60 $KUBECTL -n litellm exec -i postgres-0 -- sh -c 'pg_restore -l; rc=$?; cat >/dev/null; exit $rc' \
    < "$1" > "$TMP/list" 2>/dev/null; then how="pg_restore -l in postgres-0"; return; fi
  how="header only, pg_restore not available"; : > "$TMP/list"; [ "$(head -c5 "$1")" = PGDMP ]
}

checked=0
while IFS=$'\t' read -r tag path oid lid problem <&4; do
  [ "$problem" = "-" ] || bad "$tag$path: $problem"
  [ "$oid" != "-" ] || continue
  step="restoring $tag$path"
  if ! offsite_restic restore "$oid" --target "$TMP/out" --quiet >/dev/null; then bad "$tag$path: restore failed"; continue; fi
  f="$TMP/out$path"
  [ -s "$f" ] || { bad "$tag$path: restored file is missing or empty"; continue; }
  case "$path" in
    *.tar)  if tar -tf "$f" > "$TMP/list"; then how="tar -t, $(wc -l < "$TMP/list") entries"; else bad "$tag$path: unreadable archive"; continue; fi;;
    *.dump) if pg_readable "$f"; then how="$how, $(grep -vc '^;' "$TMP/list" || true) entries"; else bad "$tag$path: unreadable Postgres dump"; continue; fi;;
    *)      how="not empty";;
  esac
  sum="$(sha256sum < "$f")"
  if [ "$lid" != "-" ]; then
    want="$("$RESTIC" --repo "$LOCAL_REPO" --password-file "$PWFILE" --no-lock dump "$lid" "$path" | sha256sum)"
    if [ "$sum" = "$want" ]; then how="$how; checksum matches the local repository"; else bad "$tag$path: checksum differs from the local repository"; continue; fi
  else
    how="$how; NOT compared (no local snapshot)"
    [ "$LOCAL" = 0 ] || bad "$tag$path: the source snapshot is not in the local repository"
  fi
  log "ok    $tag$path ${oid:0:8} ($(stat -c %s "$f") bytes; $how)"
  rm -f -- "$f"
  checked=$((checked + 1))
done 4< "$TMP/plan"

[ "${#problems[@]}" -eq 0 ] || exit 1
date -Is > "$STATUS_DIR/restore-drill-last-success"
result ok "$checked files restored"
log "restore drill passed: $checked files restored from the off-PC backup"
