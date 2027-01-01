#!/bin/sh
# Register the scheduled jobs kept in git (jobs/), always PAUSED, when no job of that name exists yet. Never changes an existing job, so a
# job the owner resumed stays resumed. Runs in the seed-config init container. Resume one with: hermes cron resume <id>
# 1.x format: --interpreter is now a path to a Python; a .sh script runs under bash without it.
set -eu
SCRIPTS="${HERMES_HOME:-/opt/data}/scripts"
JOBS="${HERMES_HOME:-/opt/data}/cron/jobs.json"
mkdir -p "$SCRIPTS"
register() {  # name schedule script-in-/opt/dsm-jobs
  cp "/opt/dsm-jobs/$3" "$SCRIPTS/$3"
  if [ -f "$JOBS" ] && grep -q "\"name\": \"$1\"" "$JOBS"; then echo "job $1: already registered"; return; fi
  hermes cron create "$2" --name "$1" --script "$3" --no-agent --deliver local --catch-up off --paused --paused-reason "registered paused (spec 26)" >/dev/null
  echo "job $1: registered, paused"
}
register openviking-watch "*/30 * * * *" openviking_watch.py
