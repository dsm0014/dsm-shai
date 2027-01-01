#!/usr/bin/env bash
# Accept what is open now as normal for the daily security audit (spec 27). Owner only: read the finding first.
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -I -c '
import os, sys
sys.path.insert(0, os.getcwd())
import audits
new = audits.exposure()
if new is None: sys.exit("the cluster does not answer; nothing was changed")
for line in audits.compare(audits.read_json(audits.BASELINE, {}), new) or ["nothing new"]: print(line)
audits.write_json(audits.BASELINE, new)
print("accepted")'
