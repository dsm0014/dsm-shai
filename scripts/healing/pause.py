"""Stop all autonomous work, and put back exactly what was there (spec 27). No model is involved.

  pause.py            pause
  pause.py --resume   undo it
  pause.py --status

Stopped: new turns, schedules and the task board of every Hermes (Hermes's own emergency stop), delegated tasks that are already running (that
stop does not touch them), running swarm and maintainer passes, running automated Claude runs, and, through paused.json, every later
audit, test, diagnosis and automatic repair. Not stopped: backups, the heartbeat, the watchdog's checks, alerts, your own Claude sessions.

paused.json records what was already stopped before, so resuming never lifts a stop that somebody else had set. Exit 0 = done, 1 = a part failed.
hermes-next is the owner's private chat: only its stop switch is used, and only "stopped or not, and by us or not" leaves the pod.
"""
import json
import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks
import common
from common import append_jsonl, read_json, run, write_json

INSTANCES = ("hermes", "hermes-next", "hermes-tasks")
PRIVATE = ("hermes-next",)
WORK_CRONJOBS = ("repo-maintainer", "env-health")
MARK = "dsm pause-all"                                   # the reason text in Hermes's stop file: how we know that it is ours
WORKERS = ["swarm.py", "maintain.py", "orchestrate.py", "envhealth.py", "claude-haiku.sh", "claude"]

# Runs inside a pod, with ORDER set in the line before it, and prints one JSON line.
IN_POD = r'''
import json, os, signal, sqlite3, subprocess, time, urllib.request
HOME = os.environ.get("HERMES_HOME", "/opt/data")
STOP = HOME + "/ESTOP"
out = {"errors": [], "runs": 0, "runs_left": 0, "turns": 0, "workers": 0, "workers_left": 0}
def stop_text():
    try: return open(STOP, encoding="utf-8", errors="replace").read()
    except OSError: return None
def hermes(*a):
    r = subprocess.run(["hermes", *a], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if r.returncode: out["errors"].append("hermes %s failed" % a[0])
def open_runs():
    try:
        db = sqlite3.connect("file:%s/state.db?mode=ro" % HOME, uri=True, timeout=5)
        rows = db.execute("SELECT request_id FROM session_admissions WHERE status != 'terminal'").fetchall()
    except sqlite3.Error: return [], 0
    runs = sorted({r for (r,) in rows if str(r).startswith("run_")})
    return runs, len(rows) - len(runs)
def workers():
    found = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try: args = open("/proc/%s/cmdline" % pid, "rb").read().decode("utf-8", "replace").split("\0")
        except OSError: continue
        if int(pid) != os.getpid() and any(os.path.basename(a) in ORDER["workers"] for a in args[:4]): found.append(int(pid))
    return found
def end_workers():
    if "KUBERNETES_SERVICE_HOST" not in os.environ: return   # never outside a pod: the same names run on the PC
    first = len(workers())
    for s, wait in ((signal.SIGTERM, 8), (signal.SIGINT, 8), (signal.SIGKILL, 2)):
        now = workers()
        for p in now:
            try: os.kill(p, s)
            except OSError: pass
        end = time.time() + wait
        while now and time.time() < end and workers(): time.sleep(0.5)
    out["workers"], out["workers_left"] = first, len(workers())
def post(path):
    q = urllib.request.Request(ORDER.get("api", "http://127.0.0.1:8642") + path, data=b"{}", method="POST",
        headers={"Authorization": "Bearer " + os.environ.get("API_SERVER_KEY", ""), "Content-Type": "application/json"})
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=15).read()
if ORDER["do"] == "pause":
    text = stop_text()
    out["was_stopped"] = text is not None
    if text is None: hermes("pause", "--reason", ORDER["mark"])
    if not ORDER["private"]:
        runs, _ = open_runs()
        for r in runs:
            try: post("/v1/runs/%s/stop" % r)
            except Exception as e: out["errors"].append("a running task did not accept the stop (%s)" % type(e).__name__)
        end = time.time() + 25
        while runs and time.time() < end and open_runs()[0]: time.sleep(1)
        left, out["turns"] = open_runs()
        out.update(runs=len(runs), runs_left=len(left))
        end_workers()
elif ORDER["do"] == "workers":
    end_workers()
elif ORDER["do"] == "resume":
    text = stop_text()
    out["foreign"] = text is not None and ORDER["mark"] not in text
    if text is not None and not out["foreign"]: hermes("resume")
out["stopped"] = stop_text() is not None
print("RESULT " + json.dumps(out))
'''


def in_pod(pod, container, **order):
    """The pod's answer, or None."""
    script = "ORDER = %r\n%s" % (dict({"private": False, "mark": MARK, "workers": WORKERS}, **order), IN_POD)
    _, out, _ = run(["kubectl", "-n", "hermes", "exec", "-i", pod, "-c", container, "--", "python3", "-I", "-"], 110, script)
    for line in out.splitlines():
        if line.startswith("RESULT "):
            return json.loads(line[7:])
    return None


def cluster():
    """({Hermes instance that exists: its running pod or None}, [(running worker pod, container)]), or None without an answer."""
    found = checks.kube("-n", "hermes", "get", "pods,deployments")
    if found is None:
        return None
    items, only = found["items"], [n for n in os.environ.get("PAUSE_ONLY", "").split(",") if n]      # PAUSE_ONLY: for live tests
    exist = {i["metadata"]["name"] for i in items if i["kind"] == "Deployment"}
    jobs = [(p["metadata"]["name"], p["spec"]["containers"][0]["name"]) for p in items
            if p["kind"] == "Pod" and p["status"].get("phase") == "Running" and checks.owner_of(p)[0] == "Job"
            and p["metadata"]["name"].startswith(WORK_CRONJOBS)]
    return {n: checks.live_pod(items, "hermes", n) for n in only or INSTANCES if n in exist}, [] if only else jobs


def start_ticks(pid):
    """When a process started. A pid alone is not proof: numbers are given out again."""
    with open("/proc/%d/stat" % pid, encoding="ascii", errors="replace") as f:
        return f.read().rpartition(")")[2].split()[19]


def end_claude_runs():
    """Stop automated Claude runs. claude-running.json names each one's process group and when it started."""
    ended = 0
    for entry in read_json("claude-running.json", {}).values():
        try:
            if start_ticks(int(entry["pid"])) == entry["start"]:
                os.killpg(int(entry["pid"]), signal.SIGTERM)
                ended += 1
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return ended


def pause():
    state = read_json("paused.json", None)
    again = state is not None
    state = state or {"at": int(time.time()), "parts": {}}
    write_json("paused.json", state)                     # first, so that nothing new starts while the rest is stopped
    lines, bad = [], []
    ended = end_claude_runs()
    found = cluster()
    if found is None:
        bad.append("- the cluster does not answer, so Hermes, the swarm and the maintainer were NOT paused. Run /pause again when it is back.")
    else:
        for name, pod in found[0].items():
            answer = in_pod(pod, "hermes", do="pause", private=name in PRIVATE) if pod else None
            if answer is None:
                bad.append("- %s could not be reached and was NOT paused" % name)
                continue
            # A second /pause must not record our own stop as "was there before".
            part = state["parts"].setdefault(name, {"was_stopped": answer["was_stopped"]})
            write_json("paused.json", state)
            text = "- %s: %s" % (name, "was already stopped, and stays so after a resume" if part["was_stopped"] else "no new turns, schedules or tasks")
            for count, what in ((answer["runs"], "stopped %d running task(s)"), (answer["workers"], "ended %d worker process(es)"),
                                (answer["turns"], "%d chat turn(s) still finish")):
                text += "; " + what % count if count else ""
            lines.append(text)
            if not answer["stopped"] or answer["runs_left"] or answer["workers_left"] or answer["errors"]:
                bad.append("- %s: %s" % (name, "; ".join(answer["errors"]) or "something is still running"))
        for pod, container in found[1]:
            answer = in_pod(pod, container, do="workers")
            if answer is None or answer["workers_left"]:
                bad.append("- the run %s could not be ended; it gets no new work" % pod)
            else:
                lines.append("- ended the running %s" % pod.rsplit("-", 2)[0])
    lines.append("- automated Claude runs, audits, tests and automatic repairs: off%s" % ("; ended %d" % ended if ended else ""))
    append_jsonl("pause.jsonl", event="pause", ok=not bad, again=again)
    print("PAUSED, BUT NOT EVERYTHING STOPPED:" if bad else "It was already paused. Checked again." if again else "Paused. Autonomous work has stopped.")
    print("\n".join(bad + lines))
    print("Still on: backups, heartbeat, health checks, alerts, your own Claude sessions.\nTo resume, in a Claude session on this PC: bash scripts/pause-all.sh --resume")
    return 1 if bad else 0


def resume():
    state = read_json("paused.json", None)
    if state is None:
        print("It is not paused, so nothing was changed.")
        return 0
    lines, bad, parts = [], [], state["parts"]
    found = cluster() if any(not p["was_stopped"] for p in parts.values()) else None
    for name in list(parts):
        if parts[name]["was_stopped"]:
            lines.append("- %s: was stopped before the pause, so it stays stopped" % name)
            del parts[name]
            continue
        pod = found[0].get(name) if found else None
        answer = in_pod(pod, "hermes", do="resume", private=name in PRIVATE) if pod else None
        if answer is None or answer["errors"] or (answer["stopped"] and not answer["foreign"]):
            bad.append("- %s could not be reached and is still stopped" % name)
            continue
        lines.append("- %s: %s" % (name, "somebody else has stopped it since, so it stays stopped" if answer["foreign"] else "works again"))
        del parts[name]
    if bad:
        write_json("paused.json", state)                 # keeps what is left to undo
    else:
        os.remove(common.path("paused.json"))
        lines.append("- automated Claude runs, audits, tests and automatic repairs: as before the pause")
    append_jsonl("pause.jsonl", event="resume", ok=not bad)
    print("NOT FULLY RESUMED. Run this again:" if bad else "Resumed.")
    print("\n".join(bad + lines))
    print("Work that was stopped does not continue by itself. The maintainer starts at its next quarter hour; hand stopped tasks over again.")
    return 1 if bad else 0


def main(argv):
    if argv[1:] == ["--status"]:
        state = read_json("paused.json", None)
        print("paused since " + time.strftime("%Y-%m-%d %H:%M", time.localtime(state["at"])) if state else "not paused")
        return 0
    if argv[1:] not in ([], ["--resume"]):
        print(__doc__, file=sys.stderr)
        return 2
    with common.lock("pause", wait=120) as free:
        if not free:
            print("another pause or resume is still running")
            return 1
        return resume() if argv[1:] else pause()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
