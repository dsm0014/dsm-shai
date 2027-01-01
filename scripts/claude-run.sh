#!/usr/bin/env bash
# The only way to start Claude without a person: daily cap, ledger, file tools only (spec 27). See --help.
set -euo pipefail
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/healing/claude_run.py" "$@"
