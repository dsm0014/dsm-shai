#!/usr/bin/env python3
"""dsm-realm executor: the ONLY component that acts on the swarm. Single file, standard library only, so it can be mounted
into the Hermes pod from a ConfigMap (`/opt/jobs/realm/executor.py`).

It polls the spool for command files written by the realm server, validates each one against a fixed verb table and the
allowlists (fail closed), and runs the same scripts `make swarm-*` / `make maint-run` run. Chat or browser text never reaches a
shell: every subprocess gets an argument list built from validated, regex-checked names and paths found in the catalog.

Spool layout ($REALM_SPOOL): commands/<id>.json (in), results/<id>.json (out), catalog.json and heartbeat.json (out)."""
import json, os, re, signal, subprocess, sys, time

VERBS = {  # verb: (needs_repo, needs_task, spends_haiku)
    "plan": (True, True, False),
    "run": (True, True, True),
    "stop": (False, False, False),
    "maint-run": (True, False, True),
    "pause": (False, False, False),
    "resume": (False, False, False),
    "maint-suspend": (False, False, False),
    "maint-resume": (False, False, False),
}
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PLAN_VERBS_NOT_BUSY = ("plan",)  # a dry run spends nothing and the per-task lock already guards it



PLAN_MAX_STEPS = 12
RUN_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def clean(value, limit):
    """Text from the swarm: control characters become spaces, at most `limit` characters."""
    return CONTROL.sub(" ", str(value)).strip()[:limit]


def bounded_plan(state_dir, run_id, task):
    """The dry-run plan the swarm left in runs/<run_id>/plan.json, cut to what the realm may show (spec 10): at most PLAN_MAX_STEPS
    steps, each with an id, a title of at most 80 characters, a tag and the ids it depends on. None when it is missing, unreadable
    or outside the runs directory. Nothing else of the file is passed on."""
    if not isinstance(run_id, str) or not RUN_RE.match(run_id) or run_id in (".", ".."):
        return None
    base = os.path.realpath(os.path.join(state_dir, "runs"))
    path = os.path.realpath(os.path.join(base, run_id, "plan.json"))
    if os.path.dirname(os.path.dirname(path)) != base:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh).get("steps")
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(raw, list):
        return None
    steps = []
    for st in raw:
        if not isinstance(st, dict) or not isinstance(st.get("id"), str) or not st["id"]:
            continue
        deps = [clean(d, 40) for d in (st.get("deps") or []) if isinstance(d, str)][:PLAN_MAX_STEPS]
        steps.append({"id": clean(st["id"], 40), "title": clean(st.get("title", st["id"]), 80), "tag": clean(st.get("tag", "normal"), 20), "deps": deps})
        if len(steps) == PLAN_MAX_STEPS:
            break
    return {"task": clean(task, 64) if task else None, "steps": steps}


def lines_of(path, **kw):
    """The lines of a text file, closing it when the loop ends or is left early."""
    with open(path, **kw) as f:
        yield from f

def env(name, default=""):
    return os.environ.get(name, default)


def config(overrides=None):
    c = {
        "spool": env("REALM_SPOOL", "/opt/data/realm"),
        "state": env("SWARM_STATE", "/opt/data/swarm"),
        "jobs": env("REALM_JOBS", "/opt/jobs"),
        "swarm_run": env("REALM_SWARM_RUN", "/opt/jobs/swarm/run.sh"),
        "maint_run": env("REALM_MAINT_RUN", "/opt/jobs/repo-maintainer/run.sh"),
        "swarm_repos": [r for r in env("SWARM_ALLOWED_REPOS").replace(" ", "").split(",") if r],
        "maint_repos": [r for r in env("MAINT_ALLOWED_REPOS").replace(" ", "").split(",") if r],
        "ttl": int(env("REALM_COMMAND_TTL", "120") or 120),
        "fresh": int(env("REALM_RUN_FRESH_SECONDS", "3600") or 3600),
        "tick": float(env("REALM_TICK", "1.0") or 1.0),
        "hermes_bin": env("REALM_HERMES_BIN", "hermes"),
        "retention": 86400,
    }
    c.update(overrides or {})
    return c


# ---- catalog -------------------------------------------------------------------------------------------------------
def parse_top_level(path):
    """Top-level `key: value` scalars of a restricted-YAML task file. Nothing nested, nothing executed."""
    out = {}
    try:
        for line in lines_of(path, encoding="utf-8"):
            if not line or line[0] in " \t#-\n":
                continue
            k, sep, v = line.partition(":")
            if sep and re.fullmatch(r"[a-z_]+", k):
                out[k] = v.split(" #")[0].strip().strip("'\"")
    except OSError:
        pass
    return out


def load_catalog(cfg):
    tasks = []
    try:
        names = sorted(os.listdir(cfg["jobs"]))
    except OSError:
        names = []
    for d in names:
        path = os.path.join(cfg["jobs"], d, "task.yaml")
        if not os.path.isfile(path):
            continue
        t = parse_top_level(path)
        name = t.get("name") or d
        if NAME_RE.match(name) and REPO_RE.match(t.get("repo", "")):
            tasks.append({"name": name, "kind": t.get("kind") or "swarm", "repo": t["repo"], "dir": d})
    return {"ts": int(time.time()), "tasks": tasks, "swarm_repos": cfg["swarm_repos"], "maint_repos": cfg["maint_repos"],
            "maint_modes": load_maint_modes(cfg)}


def load_maint_modes(cfg):
    """`owner/name:` sections of repo-maintainer/repos.yaml with their `mode:` value (observe, merge, merge-and-run)."""
    modes, repo = {}, None
    try:
        for line in lines_of(os.path.join(cfg["jobs"], "repo-maintainer", "repos.yaml"), encoding="utf-8"):
            m = re.match(r"^([A-Za-z0-9._-]+/[A-Za-z0-9._-]+):\s*$", line)
            if m:
                repo = m.group(1)
                continue
            m = re.match(r"^\s+mode:\s*([a-z-]+)", line)
            if m and repo:
                modes[repo] = m.group(1)
    except OSError:
        pass
    return modes


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, sort_keys=True)
    os.replace(tmp, path)


# ---- validation (fail closed) ---------------------------------------------------------------------------------------
def validate(cmd, catalog, cfg, now=None):
    """Return (ok, reason, entry). entry is the catalog task for task verbs. Never raises on bad input."""
    now = time.time() if now is None else now
    if not isinstance(cmd, dict):
        return False, "malformed command", None
    cid, verb, repo, task = cmd.get("id"), cmd.get("verb"), cmd.get("repo"), cmd.get("task")
    if not isinstance(cid, str) or not ID_RE.match(cid):
        return False, "bad id", None
    if not isinstance(verb, str) or verb not in VERBS:
        return False, "unknown verb", None
    ts = cmd.get("ts")
    if isinstance(ts, bool) or not isinstance(ts, (int, float)):
        return False, "missing timestamp", None
    if now - ts > cfg["ttl"] or ts - now > 60:
        return False, "stale command (older than %ds)" % cfg["ttl"], None
    needs_repo, needs_task, spends = VERBS[verb]
    if verb in ("maint-suspend", "maint-resume"):      # spec 12, option C: the realm never changes the maintainer
        return False, "the realm does not change the maintainer; run make maint-suspend or make maint-resume in dsm-shai", None
    if spends and cmd.get("confirm") is not True:
        return False, "this verb spends Haiku calls and needs confirm:true", None
    entry = None
    if needs_repo:
        if not isinstance(repo, str) or not REPO_RE.match(repo):
            return False, "bad repo", None
        if repo not in cfg["swarm_repos"]:
            return False, "repo not in SWARM_ALLOWED_REPOS", None
        if verb == "maint-run" and repo not in cfg["maint_repos"]:
            return False, "repo not in MAINT_ALLOWED_REPOS", None
    if needs_task:
        if not isinstance(task, str) or not NAME_RE.match(task):
            return False, "bad task", None
        entry = next((t for t in catalog["tasks"] if t["name"] == task and t["repo"] == repo), None)
        if entry is None:
            return False, "task is not a catalog task of that repo", None
    return True, "", entry


# ---- process helpers -----------------------------------------------------------------------------------------------
def swarm_pids():
    """PIDs of swarm.py visible to this container (needs shareProcessNamespace in the pod to see the hermes container)."""
    pids = []
    try:
        for p in os.listdir("/proc"):
            if p.isdigit() and int(p) != os.getpid():
                try:
                    with open("/proc/%s/cmdline" % p, "rb") as fh:
                        cmd = fh.read().split(b"\0")
                except OSError:
                    continue
                if any(a.endswith(b"swarm.py") for a in cmd[:4]):
                    pids.append(int(p))
    except OSError:
        pass
    return pids


def fresh_unfinished_runs(cfg, now):
    """Run dirs with a plan, no audit line for their run id, touched within the freshness window (same rule as the server)."""
    done = set()
    try:
        for line in lines_of(os.path.join(cfg["state"], "audit.jsonl")):
            try:
                rid = json.loads(line).get("run_id")
            except ValueError:
                continue
            if rid:
                done.add(rid)
    except OSError:
        pass
    runs = os.path.join(cfg["state"], "runs")
    out = []
    try:
        for rid in os.listdir(runs):
            plan = os.path.join(runs, rid, "plan.json")
            if rid not in done and os.path.isfile(plan) and now - os.stat(os.path.join(runs, rid)).st_mtime < cfg["fresh"]:
                out.append(rid)
    except OSError:
        pass
    return out


class Executor:
    def __init__(self, cfg=None, popen=subprocess.Popen, runner=subprocess.run, killer=os.kill, pids=None):
        self.cfg = cfg or config()
        self.pids = pids or swarm_pids  # injectable so tests do not depend on host processes
        self.popen, self.runner, self.killer = popen, runner, killer
        self.children = {}  # command id -> (Popen, task)

    # -- paths
    def p(self, *a):
        return os.path.join(self.cfg["spool"], *a)

    def result(self, cid, state, message, **extra):
        write_json(self.p("results", cid + ".json"), dict({"id": cid, "state": state, "message": message, "ts": int(time.time())}, **extra))

    # -- one command
    def busy(self, now):
        if any(c.poll() is None for c, _ in self.children.values()):
            return "a swarm started from the realm is still running"
        if fresh_unfinished_runs(self.cfg, now):
            return "a swarm run is in progress (run dir has no audit entry yet)"
        if self.pids():
            return "a swarm process is running"
        return ""

    def handle(self, cmd, now=None):
        now = time.time() if now is None else now
        catalog = load_catalog(self.cfg)
        ok, why, entry = validate(cmd, catalog, self.cfg, now)
        cid = cmd.get("id") if isinstance(cmd, dict) and isinstance(cmd.get("id"), str) and ID_RE.match(cmd.get("id")) else None
        if cid is None:
            return None  # nothing safe to name a result after
        if not ok:
            self.result(cid, "refused", why)
            return "refused"
        verb = cmd["verb"]
        try:
            return getattr(self, "do_" + verb.replace("-", "_"))(cid, cmd, entry, now)
        except Exception as e:  # never let one command kill the loop; the message carries only the exception type
            self.result(cid, "failed", "executor error: %s" % type(e).__name__)
            return "failed"

    def start(self, cid, argv, task, log_name):
        os.makedirs(self.cfg["state"], exist_ok=True)
        log = open(os.path.join(self.cfg["state"], log_name), "ab")
        try:
            child = self.popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        finally:
            log.close()                                   # the child has its own copy of the descriptor
        self.children[cid] = (child, task)
        return child

    def run_id(self, task, kind):
        return ("%s-%s%s" % (task[:40], kind, time.strftime("%Y%m%dT%H%M%S")))[:64]

    def do_plan(self, cid, cmd, entry, now):
        path = os.path.join(self.cfg["jobs"], entry["dir"], "task.yaml")
        rid = self.run_id(entry["name"], "plan-")
        self.start(cid, ["bash", self.cfg["swarm_run"], path, "--dry-run", "--run-id", rid], entry["name"], entry["name"] + ".log")
        self.result(cid, "running", "dry run started (spends nothing); run %s" % rid, run_id=rid, kind="plan", task=entry["name"])
        return "running"

    def do_run(self, cid, cmd, entry, now):
        why = self.busy(now)
        if why:
            self.result(cid, "refused", "busy: " + why + "; one swarm at a time")
            return "refused"
        path = os.path.join(self.cfg["jobs"], entry["dir"], "task.yaml")
        rid = self.run_id(entry["name"], "")
        self.start(cid, ["bash", self.cfg["swarm_run"], path, "--run-id", rid], entry["name"], entry["name"] + ".log")
        self.result(cid, "running", "swarm started; run %s" % rid, run_id=rid)
        return "running"

    def do_maint_run(self, cid, cmd, entry, now):
        argv = ["bash", self.cfg["maint_run"], "--manual", "--repo", cmd["repo"], "--confirm"]
        self.start(cid, argv, None, "maintainer-realm.log")
        self.result(cid, "running", "maintainer pass started for %s" % cmd["repo"])
        return "running"

    def do_stop(self, cid, cmd, entry, now):
        pids = set(self.pids())
        for c, _ in self.children.values():
            if c.poll() is None:
                pids.add(c.pid)
        for pid in sorted(pids):
            self.killer(pid, signal.SIGTERM)
        msg = "stop signal sent to %d process(es)" % len(pids) if pids else \
            "no swarm process visible from here (if one runs in the hermes container, enable shareProcessNamespace)"
        self.result(cid, "done", msg)
        return "done"

    def _hermes(self, cid, sub, reason=None):
        argv = [self.cfg["hermes_bin"], sub] + (["--reason", reason] if reason else [])
        r = self.runner(argv, capture_output=True, timeout=30)
        ok = getattr(r, "returncode", 1) == 0
        self.result(cid, "done" if ok else "failed", "hermes %s %s" % (sub, "ok" if ok else "exit %s" % r.returncode))
        return "done" if ok else "failed"

    def do_pause(self, cid, cmd, entry, now):
        return self._hermes(cid, "pause", "paused from the realm")

    def do_resume(self, cid, cmd, entry, now):
        return self._hermes(cid, "resume")

    def do_maint_suspend(self, cid, cmd, entry, now):
        self.result(cid, "failed", "not implemented")
        return "failed"

    do_maint_resume = do_maint_suspend

    # -- loop
    def reap(self):
        for cid, (child, task) in list(self.children.items()):
            rc = child.poll()
            if rc is None:
                continue
            msg = {0: "finished ok", 3: "finished: capped"}.get(rc, "exited with code %s" % rc)
            old = {}
            try:
                with open(self.p("results", cid + ".json")) as fh:
                    old = json.load(fh)
            except (OSError, ValueError):
                pass
            extra = {k: v for k, v in old.items() if k in ("run_id", "kind", "task")}
            if old.get("kind") == "plan" and rc == 0:       # a finished dry run carries its plan, bounded (spec 10)
                plan = bounded_plan(self.cfg["state"], old.get("run_id"), old.get("task"))
                if plan is not None:
                    extra["plan"] = plan
            self.result(cid, "done" if rc in (0, 3) else "failed", msg, **extra)
            del self.children[cid]

    def tick(self, now=None):
        now = time.time() if now is None else now
        write_json(self.p("catalog.json"), load_catalog(self.cfg))
        write_json(self.p("heartbeat.json"), {"ts": int(now), "pid": os.getpid()})
        self.reap()
        cdir = self.p("commands")
        try:
            names = sorted(n for n in os.listdir(cdir) if n.endswith(".json"))
        except OSError:
            names = []
        for n in names:
            cid = n[:-5]
            if not ID_RE.match(cid) or os.path.exists(self.p("results", cid + ".json")):
                continue
            try:
                with open(os.path.join(cdir, n)) as fh:
                    cmd = json.load(fh)
            except (OSError, ValueError):
                self.result(cid, "refused", "unreadable command file") if ID_RE.match(cid) else None
                continue
            if isinstance(cmd, dict) and cmd.get("id") != cid:
                self.result(cid, "refused", "id does not match file name")
                continue
            self.handle(cmd, now)
        self.prune(now)

    def prune(self, now):
        for sub in ("commands", "results"):
            d = self.p(sub)
            try:
                for n in os.listdir(d):
                    f = os.path.join(d, n)
                    if now - os.stat(f).st_mtime > self.cfg["retention"] and not any(n[:-5] == c for c in self.children):
                        os.remove(f)
            except OSError:
                pass

    def serve(self):
        while True:
            try:
                self.tick()
            except Exception as e:
                print("realm-exec tick error: %s" % type(e).__name__, file=sys.stderr)
            time.sleep(self.cfg["tick"])


if __name__ == "__main__":
    Executor().serve()
