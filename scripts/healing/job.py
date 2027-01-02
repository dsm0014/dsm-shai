"""Runs the scheduled jobs of specs 27 and 29, and records a start and an end of each in jobs.jsonl.

  job.py NAME     run one job now (what the timers dsm-shai-job@NAME.timer do)
  job.py --list   the jobs, and how the last run of each went

A job does not send its own alarm. The watchdog reads jobs.jsonl and tells the owner about a job that failed and about one that did not run, the
same way. Exit: 0 fine or skipped, 1 the job failed or found something, 2 wrong use.
"""
import importlib
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import repairs
from common import DAY, HOUR, append_jsonl, read_json, read_jsonl, redact

# name: (module, function, oldest acceptable last run, longest run in seconds, may not run during a backup or model trial)
JOBS = {
    "security": ("audits", "security", 30 * HOUR, 20 * 60, False),
    "plan-use": ("audits", "plan_use", 30 * HOUR, 5 * 60, False),
    "memory": ("audits", "memory", 8 * DAY, 40 * 60, False),
    "full-test": ("fulltest", "full_test", 9 * HOUR, 40 * 60, True),
    "fire-drill": ("drill", "fire_drill", 33 * DAY, 60 * 60, True),
    "failure-review": ("improve", "failure_review", 30 * HOUR, 40 * 60, True),
    "bake-off": ("improve", "bake_off", 8 * DAY, 65 * 60, True),
    "skills": ("improve", "skills", 8 * DAY, 10 * 60, False),
    "scouting": ("improve", "scouting", 33 * DAY, 40 * 60, False),
    "digest": ("digest", "digest", 26 * HOUR, 10 * 60, False),
}
LOG = "jobs.jsonl"


class Skip(Exception):
    """The job has a good reason not to run now."""


def last_runs(since=0):
    """{job: (its last start, the matching end or None)}"""
    runs = {}
    for r in read_jsonl(LOG, since):
        if r.get("event") == "start":
            runs[r.get("job")] = (r, None)
        elif r.get("event") == "end" and r.get("job") in runs and runs[r["job"]][0].get("run") == r.get("run"):
            runs[r["job"]] = (runs[r["job"]][0], r)
    return runs


def perform(name):
    module, function, _, _, quiet = JOBS[name]
    if read_json("paused.json", None) and name != "digest":
        raise Skip("autonomous work is paused")
    kind, why = repairs.hold()
    if quiet and kind:
        raise Skip(why)
    return getattr(importlib.import_module(module), function)()


def main(argv):
    if argv[1:] == ["--list"]:
        runs = last_runs()
        for name in JOBS:
            start, end = runs.get(name, (None, None))
            print("%-14s %s" % (name, "never ran" if not start else "%s  %s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(start["at"])), (
                "no end recorded" if not end else "skipped: " + end["skipped"] if end.get("skipped") else ("ok: " if end["ok"] else "FAILED: ") + end["text"].split("\n")[0]))))
        return 0
    if len(argv) != 2 or argv[1] not in JOBS:
        print(__doc__, file=sys.stderr)
        return 2
    name = argv[1]
    with common.lock("job-" + name) as free:
        if not free:
            print("%s is already running" % name)
            return 0
        run = "%d-%d" % (time.time(), os.getpid())
        append_jsonl(LOG, event="start", job=name, run=run)
        skipped, ok = None, False
        try:
            ok, text = perform(name)
        except Skip as e:
            skipped, ok, text = str(e), True, "skipped: %s" % e
        except (Exception, subprocess.SubprocessError) as e:  # the end must be recorded whatever happens
            text = "the job itself broke (%s: %s)" % (type(e).__name__, str(e)[:200])
        text = redact(text)[:3000]
        append_jsonl(LOG, event="end", job=name, run=run, ok=ok, text=text, **({"skipped": skipped} if skipped else {}))
        print(text)
        return 0 if ok else 1


if __name__ == "__main__":
    sys.modules["job"] = sys.modules["__main__"]         # so that `from job import Skip` in a job is this very class
    sys.exit(main(sys.argv))
