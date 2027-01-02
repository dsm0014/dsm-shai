"""The watchdog (spec 27): one pass every 5 minutes from a systemd user timer. It runs the checks, repairs what it may, and tells the owner.
No model is involved.

  watchdog.py             one pass (the timer)
  watchdog.py --show      the last result, without checking again
  watchdog.py --dry-run   check now and print; change and send nothing
  watchdog.py --fix-now   the owner asked (/fix, scripts/heal.sh --now): check, repair every fault that has an approved repair, answer

A fault counts when two passes in a row see it. Then, with HEAL_MODE=auto in ~/.config/dsm-shai/healing.env, it gets at most two repairs in
six hours; the owner hears about it when those did not help, or at once when there is no approved repair. Without that line the watchdog only
reports what it would have done. State: watchdog.json (last results), faults.json, heal.jsonl (every repair) in ~/.local/state/dsm-shai.
"""
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import checks
import common
import repairs
from common import DAY, HOUR, append_jsonl, log, notify, read_json, write_json

CONFIRM, CONFIRM_UNKNOWN = 2, 6                          # passes
REPEAT = DAY                                             # a fault that stays is mentioned again after this long
# Repair the thing that others depend on first. Only one cluster repair and one host repair per pass.
ORDER = ("flux:gitrepository", "mesh:", "squid", "service:egress-proxy", "model", "service:llamacpp", "service:litellm", "service:openviking",
         "service:hermes", "service:", "flux:", "remote-control", "unit:")
BACKUP_TOUCHES = ("service:", "pods", "pod:", "mesh:", "squid", "model", "cron:", "job:", "flux:")
BLIND_COVERS = {"pods": ("service:", "pod:", "cron:", "job:"), "jobs": ("cron:", "job:"), "units": ("unit:",), "backups": ("backup-", "restore-drill"), "scheduled-jobs": ("scheduled:",)}


def rank(key):
    return next((i for i, prefix in enumerate(ORDER) if key.startswith(prefix)), len(ORDER))


def spent(fault, now):
    return [t for t in fault.get("attempts", []) if now - t < repairs.WINDOW]


def update(faults, results, now):
    """Count the faults seen in this pass. Returns the keys that are gone. A check that could not run changes nothing for its faults."""
    seen = {}
    for r in results:
        if r["status"] == checks.BROKEN:
            seen[r["key"]] = r
        elif r["status"] == checks.UNKNOWN:
            seen["blind:" + r["key"]] = dict(r, fix=None)
    blind = {r["key"] for r in results if r["status"] == checks.UNKNOWN}
    starting = {r["key"] for r in results if r["status"] == checks.STARTING}
    for key, r in seen.items():
        f = faults.setdefault(key, {"first": now, "count": 0, "attempts": []})
        if not f["count"]:
            f["first"] = now
        f.update(count=f["count"] + 1, last=now, detail=r["detail"], fix=r["fix"], owner=r["owner"])
    gone = []
    for key, f in list(faults.items()):
        plain = key.removeprefix("blind:")
        if key in seen or key in starting or ("cluster" in seen and plain.startswith(BACKUP_TOUCHES)):
            continue
        if any(plain.startswith(BLIND_COVERS.get(b, b)) for b in blind):
            continue
        if f["count"]:
            gone.append(key)
            f["count"] = 0
        elif not spent(f, now):
            del faults[key]                              # kept until here so that a fault that comes back does not get new attempts
    return gone


def confirmed(key, fault):
    return fault["count"] >= (CONFIRM_UNKNOWN if key.startswith("blind:") else CONFIRM)


def one_pass(results, faults, now, mode="report", hold=(None, ""), paused=False, act=repairs.perform, say=notify, explain=None):
    """Decide and act on one set of results. Returns the lines it logged. Pure apart from act and say, so tests can run it."""
    lines, news, done_kinds = [], [], set()
    if hold[0] == "backup":
        results = [r for r in results if not r["key"].startswith(BACKUP_TOUCHES)]
        keep = {k: f for k, f in faults.items() if k.startswith(BACKUP_TOUCHES) or k.startswith("blind:")}
        for k in keep:
            del faults[k]
        gone = update(faults, results, now)
        faults.update(keep)
    else:
        keep, gone = {}, update(faults, results, now)
    for key in gone:
        f = faults.get(key) or {}
        text = "%s: fine again" % key + (" after: %s" % f["did"] if f.get("did") else "")
        if f.get("told") or f.get("did"):
            news.append(("info", text, key, f))
        lines.append("RECOVERED " + text)
        f.update(told=None, did=None, would=None)
    for key in sorted((k for k, f in faults.items() if f["count"] and k not in keep and confirmed(k, f)), key=rank):
        f = faults[key]
        tries, kind = spent(f, now), "host" if key.startswith(("remote-control", "unit:")) else "cluster"
        why_not = ""
        if not f["fix"]:
            why_not = "There is no approved repair."
        elif len(tries) >= repairs.ATTEMPTS:
            why_not = "Tried %d times in 6 hours (%s), and it is still broken." % (len(tries), repairs.describe(f["fix"]))
        elif paused:
            why_not = "Autonomous work is paused, so nothing was repaired."
        elif hold[0]:
            why_not = "Not repaired: %s." % hold[1]
        elif mode != "auto" and key not in checks.CANARIES:
            why_not = "Report only: it would %s." % repairs.describe(f["fix"])
            if not f.get("would"):
                append_jsonl("heal.jsonl", fault=key, repair=f["fix"], by="watchdog", outcome="report-only")
                f["would"] = now
        if tries and now - tries[-1] < repairs.SETTLE:
            lines.append("WAITING   %s: the last repair gets time to work" % key)
            continue
        if not why_not:
            if kind in done_kinds:
                lines.append("QUEUED    %s: after the repair above" % key)
                continue
            done_kinds.add(kind)
            f["attempts"] = tries + [now]
            worked, text = act(f["fix"], len(tries) + 1)
            f["did"] = text
            append_jsonl("heal.jsonl", fault=key, repair=f["fix"], by="watchdog", outcome="done" if worked else "failed", text=text)
            lines.append("REPAIR    %s: %s" % (key, text))
            continue
        lines.append("BROKEN    %s: %s %s" % (key, f["detail"], why_not))
        # "soon" holds are over in minutes: wait for the repair instead of raising an alert.
        if f["fix"] and hold[0] == "soon" and now - f["first"] < HOUR:
            continue
        exhausted = len(tries) >= repairs.ATTEMPTS and f["fix"]
        if f.get("told") and now - f["told"] < REPEAT and not (exhausted and not f.get("told_exhausted")):
            continue
        f["told_exhausted"] = bool(exhausted)
        if exhausted and mode == "auto" and not paused and explain and key not in checks.CANARIES and now - f.get("diagnosed", 0) > DAY:
            f["diagnosed"] = now
            why_not += " " + explain(key)
        news.append(("critical" if exhausted or key in ("cluster", "backup-local", "backup-offsite") else "warn",
                     "%s\n  %s%s" % (f["detail"], why_not, " Command: " + f["owner"] if f.get("owner") else ""), key, f))
    tell(news, now, say, lines)
    return lines


def tell(news, now, say, lines):
    """One message per pass and level, so that one cause with many symptoms is one message."""
    for level in ("critical", "warn", "info"):
        mine = [n for n in news if n[0] == level]
        if not mine:
            continue
        title = "%d fault%s on dsm-shai" % (len(mine), "" if len(mine) == 1 else "s") if level != "info" else "Fixed on dsm-shai"
        outcome = say(level, title, "\n".join("- " + n[1] for n in mine))
        lines.append("MESSAGE   %s (%d): %s" % (level, len(mine), outcome))
        append_jsonl("messages.jsonl", level=level, faults=[n[2] for n in mine], outcome=outcome)
        for _, _, key, f in mine:
            if level != "info" and outcome != "failed":
                f["told"] = now
                f["told_how"] = outcome
    return lines


def forget_unsent(faults, telegram_ok):
    """Faults that only reached the log file are told again once the bot works."""
    for f in faults.values():
        if telegram_ok and f.get("told") and f.get("told_how") == "not configured":
            f["told"] = None


def show(results, at=None):
    names = ((checks.BROKEN, "BROKEN"), (checks.UNKNOWN, "CANNOT CHECK"), (checks.STARTING, "STARTING"), (checks.OFF, "OFF ON PURPOSE"),
             (checks.NOT_CONFIGURED, "NOT CONFIGURED YET"), (checks.OK, "FINE"))
    out = ["Checked %s" % time.strftime("%Y-%m-%d %H:%M", time.localtime(at))] if at else []
    for status, title in names:
        mine = [r for r in results if r["status"] == status]
        if mine:
            out.append("%s (%d)" % (title, len(mine)))
            out += ["  %s: %s%s" % (r["key"], r["detail"], "  -> " + (r["owner"] or repairs.describe(r["fix"] or "")) if status == checks.BROKEN and (r["owner"] or r["fix"]) else "") for r in mine]
    return "\n".join(out)


def save(results, now):
    write_json("watchdog.json", {"at": int(now), "mode": mode_setting(), "results": results})


def explain(fault):
    """Start the diagnosis beside this pass: it takes minutes, and a pass must not."""
    code, _, _ = common.run(["systemd-run", "--user", "--collect", "--quiet", "--unit=dsm-shai-diagnosis", "--property=RuntimeMaxSec=2700",
                             sys.executable, "-I", common.os.path.join(common.ROOT, "scripts", "healing", "diagnose.py"), fault], 20)
    return "Claude is looking into it; a second message follows." if code == 0 else "No diagnosis was started (another one may be running)."


def mode_setting():
    return "auto" if common.setting("HEAL_MODE") == "auto" else "report"


def scheduled():
    now = time.time()
    results = checks.run_all(now)
    faults = read_json("faults.json", {})
    forget_unsent(faults, any(r["key"] == "telegram" and r["status"] == checks.OK for r in results))
    hold = repairs.hold()
    lines = one_pass(results, faults, now, mode_setting(), hold, paused=bool(read_json("paused.json", None)), explain=explain)
    write_json("faults.json", faults)
    save(results, now)
    if hold[0]:
        lines.append("HOLD      " + hold[1])
    log("\n".join(lines + ["%d checks, %d broken, %d not configured, mode %s"
                           % (len(results), sum(r["status"] == checks.BROKEN for r in results), sum(r["status"] == checks.NOT_CONFIGURED for r in results), mode_setting())]))
    return 0


def fix_now(results=None, act=repairs.perform, hold=None):
    """The owner asked. One look is enough, every fault with an approved repair gets one, and the reply says what happened."""
    now = time.time()
    results = results if results is not None else checks.run_all(now)
    faults = read_json("faults.json", {})
    hold = hold or repairs.hold()
    broken = sorted((r for r in results if r["status"] == checks.BROKEN), key=lambda r: rank(r["key"]))
    if not broken:
        unknown = [r["detail"] for r in results if r["status"] == checks.UNKNOWN]
        print("Nothing is broken, so nothing was done." + ("\nCould not check: " + "; ".join(unknown) if unknown else ""))
        return 0
    out, ok, seen = [], True, set()
    for r in broken:
        f = faults.setdefault(r["key"], {"first": now, "count": 1, "attempts": [], "last": now})
        f.update(detail=r["detail"], fix=r["fix"], owner=r["owner"])
        tries = spent(f, now)
        if not r["fix"]:
            out.append("- %s\n  No approved repair.%s" % (r["detail"], " You can run: " + r["owner"] if r["owner"] else ""))
        elif hold[0]:
            out.append("- %s\n  Not repaired: %s." % (r["detail"], hold[1]))
        elif r["fix"] in seen:
            out.append("- %s\n  Covered by the repair above." % r["detail"])
        elif len(tries) >= repairs.OWNER_ATTEMPTS:
            out.append("- %s\n  Already tried %d times in 6 hours. It needs a person." % (r["detail"], len(tries)))
        else:
            seen.add(r["fix"])
            f["attempts"] = tries + [now]
            worked, text = act(r["fix"], len(tries) + 1)
            f["did"] = text
            ok = ok and worked
            append_jsonl("heal.jsonl", fault=r["key"], repair=r["fix"], by="owner", outcome="done" if worked else "failed", text=text)
            out.append("- %s\n  %s. Look again with /status in two minutes." % (r["detail"], text[:1].upper() + text[1:]))
    write_json("faults.json", faults)
    print("%d broken:\n%s" % (len(broken), common.redact("\n".join(out))))
    return 0 if ok else 1


def main(argv):
    option = argv[1] if len(argv) == 2 else "" if len(argv) == 1 else "?"
    if option == "--show":
        last = read_json("watchdog.json", None)
        print(show(last["results"], last["at"]) if last else "the watchdog has not run yet")
        return 0
    if option == "--dry-run":
        results = checks.run_all()
        print(show(results, time.time()))
        kind, why = repairs.hold()
        print("Repairs: %s%s" % (mode_setting(), "; on hold: " + why if kind else ""))
        return 1 if any(r["status"] == checks.BROKEN for r in results) else 0
    if option not in ("", "--fix-now"):
        print(__doc__, file=sys.stderr)
        return 2
    with common.lock("watchdog", wait=150 if option else 0) as mine:
        if not mine:
            print("another pass is still running")
            return 1 if option else 0
        return fix_now() if option else scheduled()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
