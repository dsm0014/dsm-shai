#!/usr/bin/env bash
# Stop all autonomous work (the /pause command, spec 27): Hermes turns and schedules, delegated tasks that are running, the swarm, the
# maintainer, automated Claude runs, audits and automatic repairs. Backups, the heartbeat, health checks and alerts go on.
# Usage: scripts/pause-all.sh            pause, and say how to resume
#        scripts/pause-all.sh --resume   put back exactly what was there before
#        scripts/pause-all.sh --status
# Exit 0 = done, 1 = a part could not be stopped or resumed (the text says which), 2 = wrong use.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
exec python3 -I "$here/healing/pause.py" "$@"
