#!/usr/bin/env python3
"""Copy the live Hermes data into the hermes-next volume, once (spec 26). Runs as an init container.

The live volume is mounted read-only and the live pod keeps running. Databases are copied with SQLite's online backup, which gives one
consistent snapshot that includes the write-ahead log. Other files are copied from a list; anything not on the list stays behind and
its name is logged. A marker file makes this a one-time step: a restart never overwrites what hermes-next has written since.

Two Hermes must not do the same work, so in the COPY only:
  - every scheduled job is paused, whatever its state was, and open task-board tasks are blocked;
  - unfinished requests, chat routes, gateway heartbeats, leases and undelivered messages are dropped, so nothing is resumed or sent twice;
  - credentials, pairing approvals, plugins, and the swarm, maintainer and realm folders are not copied.

Exit 0 = the copy is there (new or earlier). Exit 1 = it failed: the pod does not start, and the next restart tries again.
"""
import datetime
import json
import os
import shutil
import sqlite3
import sys

SRC = os.environ.get("SEED_SRC", "/live")
DST = os.environ.get("SEED_DST", "/opt/data")
MARKER = ".seeded-from-live.json"
DATABASES = ("state.db", "kanban.db", "projects.db", "response_store.db", "cron/executions.db")
FILES = ("cron/jobs.json",)
FOLDERS = ("skills", "memories", "sessions", "scripts", "kanban", "plans", "skins", "cron/output")
# Tables that describe work in flight or who is running it. Emptied in the copy.
TRANSIENT_TABLES = ("gateway_heartbeats", "gateway_routing", "session_turn_leases", "compression_locks", "async_delegations",
                    "delivery_obligations", "worker_executions", "kanban_notify_subs")
PAUSED_REASON = "copied from the live Hermes, paused (spec 26)"


def copy_database(src, dst):
    """Online backup of src into dst, then an integrity check. The source is opened read-only."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".seeding"
    for leftover in (tmp, tmp + "-wal", tmp + "-shm"):
        if os.path.exists(leftover):
            os.remove(leftover)
    # A database that no process has open has no -shm file, and SQLite cannot create one on a read-only mount. Nobody is writing to it
    # then, so copy its files instead; the integrity check below would show a writer that appeared in between.
    idle = not os.path.exists(src + "-shm")
    if idle:
        for suffix in ("", "-wal"):
            if os.path.exists(src + suffix):
                shutil.copyfile(src + suffix, tmp + suffix)
    source = None if idle else sqlite3.connect("file:%s?mode=ro" % src, uri=True, timeout=60)
    target = sqlite3.connect(tmp)
    try:
        if source:
            source.backup(target)
        target.execute("PRAGMA journal_mode=DELETE")
        verdict = target.execute("PRAGMA integrity_check").fetchone()[0]
        if verdict != "ok":
            raise RuntimeError("integrity check of %s: %s" % (os.path.basename(src), verdict))
        tables = {r[0] for r in target.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in TRANSIENT_TABLES:
            if table in tables:
                target.execute('DELETE FROM "%s"' % table)
        if "session_admissions" in tables:
            target.execute("DELETE FROM session_admissions WHERE status != 'terminal'")
        if "tasks" in tables:  # task board: work that was queued or running waits for a person
            target.execute("UPDATE tasks SET status='blocked' WHERE status NOT IN ('done', 'archived', 'blocked', 'triage')")
        target.commit()
        counts = {t: target.execute('SELECT count(*) FROM "%s"' % t).fetchone()[0] for t in ("sessions", "messages", "tasks") if t in tables}
    finally:
        target.close()
        if source:
            source.close()
    os.chmod(tmp, 0o600)
    os.replace(tmp, dst)
    return counts


def pause_jobs(doc, now):
    """Every job paused, in the shape `hermes cron create --paused` writes. Returns how many were active before."""
    jobs = doc.get("jobs", []) if isinstance(doc, dict) else []
    active = 0
    for job in jobs:
        if job.get("enabled", True) or job.get("state") != "paused":
            active += 1
            job.update(paused_at=now, paused_reason=PAUSED_REASON)
        job.update(enabled=False, state="paused", next_run_at=None)
    return len(jobs), active


def main():
    marker = os.path.join(DST, MARKER)
    if os.path.exists(marker):
        print("already seeded: %s" % open(marker, encoding="utf-8").read().strip())
        return 0
    if not os.path.isfile(os.path.join(SRC, "state.db")):
        print("no live Hermes data at %s: refusing to start with an empty copy" % SRC, file=sys.stderr)
        return 1
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report = {"seeded_at": now, "rows": {}}
    for name in DATABASES:
        if os.path.isfile(os.path.join(SRC, name)):
            report["rows"][name] = copy_database(os.path.join(SRC, name), os.path.join(DST, name))
    for name in FOLDERS:
        src = os.path.join(SRC, name)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(DST, name), dirs_exist_ok=True, symlinks=True,
                            ignore=shutil.ignore_patterns("*.lock", "*.sock", "*.pid", "*-wal", "*-shm"))
    jobs_file = os.path.join(SRC, "cron/jobs.json")
    if os.path.isfile(jobs_file):
        with open(jobs_file, encoding="utf-8") as f:
            doc = json.load(f)
        report["jobs"], report["jobs_that_were_active"] = pause_jobs(doc, now)
        os.makedirs(os.path.join(DST, "cron"), exist_ok=True)
        with open(os.path.join(DST, "cron/jobs.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
    known = {n.split("/")[0] for n in DATABASES + FILES + FOLDERS}
    print("not copied: " + " ".join(sorted(n for n in os.listdir(SRC) if n not in known)))
    with open(marker + ".tmp", "w", encoding="utf-8") as f:
        json.dump(report, f)
    os.replace(marker + ".tmp", marker)
    print("seeded: %s" % json.dumps(report))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as e:
        print("seeding failed, nothing is marked as done: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        sys.exit(1)
