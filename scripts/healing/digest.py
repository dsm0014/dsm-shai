"""The morning digest (spec 27): one Telegram message, written by this script without a model. What is broken comes first.
It also runs while autonomous work is paused, and says so. It counts things; it never quotes a chat or a task."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audits
import checks
import claude_run
import common
from common import DAY, HOUR, age_text, notify, read_json, read_jsonl, run

REPO = "dsm0014/dsm-shai"
MAX = 3600                                               # notify.sh cuts at 3800, title included


def pulls():
    """(open pull requests as lines, how many were merged in the last day), or None."""
    code, out, _ = run(["gh", "pr", "list", "-R", REPO, "--state", "open", "--limit", "30", "--json", "number,title"], 40)
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - DAY))
    code2, out2, _ = run(["gh", "pr", "list", "-R", REPO, "--state", "merged", "--limit", "60", "--search", "merged:>" + since, "--json", "number"], 40)
    try:
        return (["#%d %s" % (p["number"], p["title"][:70]) for p in json.loads(out)], len(json.loads(out2))) if code == code2 == 0 else None
    except (ValueError, KeyError, TypeError):
        return None


def compose(now):
    """(level, title, body)"""
    last, level, out = read_json("watchdog.json", {}), "info", []
    results, age = last.get("results", []), now - last.get("at", 0)
    by = lambda status: [r for r in results if r["status"] == status]
    broken, blind, missing = by(checks.BROKEN), by(checks.UNKNOWN), by(checks.NOT_CONFIGURED)
    if age > 15 * 60:
        level = "warn"
        out.append("THE WATCHDOG IS NOT RUNNING. Last check: %s" % (age_text(age) + " ago" if last else "never"))
    if broken:
        level = "warn"
        out.append("BROKEN (%d)\n%s" % (len(broken), "\n".join("- " + r["detail"].split("\n")[0][:200] for r in broken[:8])))
    if blind:
        out.append("COULD NOT CHECK\n" + "\n".join("- " + r["detail"][:150] for r in blind[:5]))
    paused = read_json("paused.json", None)
    if paused:
        out.append("PAUSED since %s. To resume, in a Claude session on the PC: bash scripts/pause-all.sh --resume" % time.strftime("%b %d %H:%M", time.localtime(paused["at"])))

    heal = read_jsonl("heal.jsonl", now - DAY)
    done, failed, would = ([r for r in heal if r.get("outcome") == o] for o in ("done", "failed", "report-only"))
    line = "Repairs, last day: %d done, %d failed" % (len(done), len(failed))
    if last.get("mode") != "auto":
        line += ", %d only reported (automatic repairs are off)" % len(would)
    names = sorted({r["fault"] for r in done + failed + would if r["fault"] not in checks.CANARIES})
    out.append(line + ("\n  " + ", ".join(names[:6]) if names else ""))

    ages = ["%s %s" % (label, age_text(now - t) + " ago" if t else "NEVER") for label, t in (
        ("local", checks.read_time("last-success")), ("off-PC", checks.read_time("offsite-last-success")), ("restore drill", checks.read_time("restore-drill-last-success")))]
    out.append("Backups: " + ", ".join(ages))

    jobs = [r for r in read_jsonl("jobs.jsonl", now - DAY) if r.get("event") == "end" and r.get("job") != "digest"]
    bad, skipped = sorted({r["job"] for r in jobs if not r["ok"]}), [r for r in jobs if r.get("skipped")]
    out.append("Jobs, last day: %d fine, %d skipped%s" % (sum(r["ok"] for r in jobs) - len(skipped), len(skipped), ", FAILED: " + ", ".join(bad) if bad else ""))

    for r in jobs:                                       # the improvement loop (spec 29) speaks only when there is something to decide or to know
        if r["job"] == "bake-off" and r["ok"] and not r.get("skipped"):
            out.append(r["text"][:500])
    ideas = read_json("scouting.json", {})
    if ideas.get("suggestions") and now - ideas.get("at", 0) < DAY:
        out.append("IDEAS, this month's scouting\n" + "\n".join(ideas["suggestions"]))

    starts = [r for r in read_jsonl(claude_run.LEDGER, now - DAY) if r.get("event") == "start"]
    haiku = audits.haiku_calls()
    out.append("Automated Claude runs, last day: %d (cap %d a day)%s\nClaude calls by the live Hermes jobs today: %s" % (
        len(starts), claude_run.CAP, ": " + ", ".join(sorted({r["purpose"] for r in starts})) if starts else "", "unknown" if haiku is None else haiku))

    prs = pulls()
    out.append("Pull requests: GitHub did not answer" if prs is None else "Pull requests: %d merged in the last day, %d open%s" % (
        prs[1], len(prs[0]), "".join("\n- " + p for p in prs[0][:6]) + ("\n- and %d more" % (len(prs[0]) - 6) if len(prs[0]) > 6 else "")))
    out += [r["detail"] for r in results if r["key"].startswith("remote-control") and r["status"] == checks.OK]
    if missing:
        out.append("NOT SET UP YET\n" + "\n".join("- " + r["detail"][:160] for r in missing[:6]))
    title = "%s: %s" % (time.strftime("%a %b %d", time.localtime(now)), "%d thing%s broken" % (len(broken), "" if len(broken) == 1 else "s") if broken else
                        "look at the watchdog" if level == "warn" else "nothing broken, but not everything could be checked" if blind else "everything works")
    return level, title, common.redact("\n\n".join(out))[:MAX]


def digest():
    level, title, body = compose(time.time())
    outcome = notify(level, title, body)
    return outcome != "failed", "Digest %s\n%s\n\n%s" % (outcome, title, body)
