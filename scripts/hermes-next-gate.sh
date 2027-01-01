#!/usr/bin/env bash
# Progress of the spec 26 gate: seven days in a row on which a handed-off task finished and its result was fetched, with no task lost.
# Reads the ask-hermes ledger on this PC and checks every task id against the Hermes database in the pod, so a line written by hand does
# not count. Trial tasks (--test) do not count. Read-only. Exit 0 = passed, 1 = not yet, 2 = cannot tell.
set -uo pipefail
LEDGER="${ASK_HERMES_LEDGER:-$HOME/.local/state/dsm-shai/ask-hermes.jsonl}"
usage() {
  if [ -n "${GATE_USAGE_FILE:-}" ]; then cat "$GATE_USAGE_FILE"; return; fi   # tests
  timeout 30 kubectl -n hermes exec -i deploy/hermes-next -c hermes -- python3 -I - <<'PY'
import json, sqlite3
db = sqlite3.connect("file:/opt/data/state.db?mode=ro", uri=True, timeout=5)
runs = [r[0] for r in db.execute("SELECT id FROM sessions WHERE source='api_server' AND id LIKE 'run_%'")]
chat = [r[0] for r in db.execute("SELECT DISTINCT date(m.timestamp,'unixepoch','localtime') FROM messages m JOIN sessions s ON s.id=m.session_id "
                                 "WHERE s.source='telegram' AND m.role='user' ORDER BY 1 DESC LIMIT 14")]
print(json.dumps({"runs": runs, "telegram_days": chat}))
PY
}
usage_json="$(usage 2>/dev/null)" || { echo "Gate: cannot tell. The hermes-next pod does not answer."; exit 2; }
LEDGER="$LEDGER" USAGE="$usage_json" python3 -I - <<'PY'
import datetime, json, os, sys, time
try:
    usage = json.loads(os.environ["USAGE"])
    known = set(usage["runs"])
except (ValueError, KeyError, TypeError):
    print("Gate: cannot tell. The usage data from the pod is not readable."); sys.exit(2)
tasks = {}
try:
    with open(os.environ["LEDGER"], encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
                tasks.setdefault(row["run"], {})[row["event"]] = row
            except (ValueError, KeyError, TypeError):
                continue
except OSError:
    pass
real = {r: e for r, e in tasks.items() if "started" in e and not e["started"].get("test") and r in known}
day = lambda at: datetime.date.fromtimestamp(at)
now = int(os.environ.get("GATE_NOW") or time.time())
good = {}
for e in real.values():
    if e.get("ended", {}).get("status") == "completed" and "fetched" in e:
        good[day(e["started"]["at"])] = good.get(day(e["started"]["at"]), 0) + 1
today = day(now)
at = today if today in good else today - datetime.timedelta(days=1)   # today may still come
streak = 0
while at in good:
    streak, at = streak + 1, at - datetime.timedelta(days=1)
first = at + datetime.timedelta(days=1)
# Lost: no result fetched a day after the start, when Hermes no longer has it.
lost = [r for r, e in real.items() if "fetched" not in e and now - e["started"]["at"] > 86400 and day(e["started"]["at"]) >= first]
failed = sum(1 for e in real.values() if e.get("ended", {}).get("status") not in (None, "completed"))
print("Tasks handed over: %d (trials and unknown ids left out: %d). Completed and fetched: %d. Failed or stopped: %d."
      % (len(real), sum("started" in e for e in tasks.values()) - len(real), sum(good.values()), failed))
print("Days in a row with a task that came back: %d of 7%s" % (streak, ", since %s" % first if streak else ""))
print("Tasks whose result was never fetched in that time: %d" % len(lost))
print("Days with Telegram messages in the last two weeks: %d (information only)" % len(usage.get("telegram_days") or []))
passed = streak >= 7 and not lost
print("Gate: PASSED" if passed else "Gate: not passed yet")
sys.exit(0 if passed else 1)
PY
