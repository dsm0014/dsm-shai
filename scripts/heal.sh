#!/usr/bin/env bash
# The approved repairs (spec 27): restart a service, unload the model, re-sync Flux. They never delete anything and never touch data, secrets,
# permissions or network rules. A stuck job is reported with the command that clears it, because clearing it means deleting it.
# Usage: scripts/heal.sh --now    check, repair every fault that has an approved repair, and say what was done (the /fix command)
#        scripts/heal.sh --check  check and report only
#        scripts/heal.sh --mode   are automatic repairs on
# Automatic repairs are switched by one line, HEAL_MODE=auto, in ~/.config/dsm-shai/healing.env (absent = report only).
# Exit 0 = done or nothing to do, 1 = something failed or is still broken, 2 = wrong use.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/lib/wsl/lib" XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
case "${1:-}" in
  --now) exec python3 -I "$here/healing/watchdog.py" --fix-now;;
  --check) exec python3 -I "$here/healing/watchdog.py" --dry-run;;
  --mode) grep -qx 'HEAL_MODE=auto' "$HOME/.config/dsm-shai/healing.env" 2>/dev/null && echo "automatic repairs are ON" || echo "automatic repairs are OFF (report only)";;
  *) sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 2;;
esac
