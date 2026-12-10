"""Environment health pass (env-health, every two hours): check the cluster, the Hermes state it writes and the egress path,
append one JSON line to /opt/data/envhealth/audit.jsonl, and open one PR per warning (docs/health/ finding file, plus the
result of a cluster fix when one applies). The pass merges a PR only when merge_blockers() returns nothing.

Usage: envhealth.py [--dry-run]
Exit: 0 pass done (warnings are reported, not failures), 1 the pass itself failed, 2 refused.
Standard library only. Pure decision functions (evaluate, plan, merge_blockers, path_allowed, failed_job_targets) take plain
dicts and never touch the network, so deploy/hermes/jobs/env-health/tests can cover them offline.

Kill switches: /opt/data/ESTOP or /opt/data/envhealth/disabled stop the pass before any action.
/opt/data/envhealth/no-merge keeps every check and PR but merges nothing."""
import base64, json, os, re, socket, ssl, sys, time, urllib.error, urllib.parse, urllib.request

HERMES_HOME = os.environ.get("HERMES_HOME", "/opt/data")
STATE = os.environ.get("ENVHEALTH_STATE", os.path.join(HERMES_HOME, "envhealth"))
MAINT_STATE = os.environ.get("MAINT_STATE", os.path.join(HERMES_HOME, "maintainer"))
SWARM_STATE = os.environ.get("SWARM_STATE", os.path.join(HERMES_HOME, "swarm"))
SA_DIR = os.environ.get("ENVHEALTH_SA_DIR", "/var/run/secrets/kubernetes.io/serviceaccount")
KUBE_API = os.environ.get("ENVHEALTH_KUBE_API", "https://kubernetes.default.svc")
GITHUB_API = os.environ.get("ENVHEALTH_GITHUB_API", "https://api.github.com")
REPO = os.environ.get("ENVHEALTH_REPO", "dsm0014/dsm-shai")
REPO_ALLOWLIST = ("dsm0014/dsm-shai",)
NAMESPACES = ("hermes", "ollama", "openviking", "litellm", "egress-proxy", "istio-system", "monitoring", "flux-system")
HTTP_CHECKS = {
    "realm": "http://realm.hermes.svc:8080/api/health",
    "litellm": "http://litellm.litellm.svc:4000/health/liveliness",
    "openviking": "http://openviking.openviking.svc:1933/health",
}
SQUID_HOST, SQUID_PORT, SQUID_TARGET = "squid.egress-proxy.svc", 3128, "api.github.com:443"
TITLE_PREFIX = "env-health: "
BRANCH_PREFIX = "env-health/"
LABEL = "env-health"
MAINTAINER_STALE_SECONDS = 2 * 3600          # the maintainer runs every 15 minutes; two hours without a run is a problem
REPO_WORK_WINDOW, REPO_WORK_FAILED_MIN = 5, 4  # the last five repo-work runs with four or more failed
MAX_MERGES_PER_PASS = 1
MAX_MERGES_PER_DAY = 6
MAX_PRS_PER_PASS = 3
COOLDOWN_SECONDS = 6 * 3600                  # a finding that already had a PR in the last six hours gets no new one
CHECK_WAIT_SECONDS = 1200                    # how long one pass polls the head checks of a PR before giving up
CHECK_POLL_SECONDS = 30
CHECK_PASS = ("success", "neutral", "skipped")
CLUSTER_FIXES = ("delete-squid-pod", "delete-failed-job-pods", "delete-unenrolled-pods")

# Merge allowlist. A path must match ALLOW and must match none of DENY. DENY is checked first; the deploy/ exception is only
# for the job test directories, so a manifest, RBAC, NetworkPolicy, mesh policy, secret or Flux file is always refused.
ALLOW = [re.compile(p) for p in (
    r"^docs/health/[A-Za-z0-9._-]+\.md$",
    r"^deploy/hermes/jobs/[A-Za-z0-9_-]+/tests/[A-Za-z0-9_./-]+$",
    r"^scripts/check-[a-z0-9-]+\.(?:py|sh)$",
)]
DENY = [re.compile(p, re.I) for p in (
    r"^deploy/(?!hermes/jobs/[A-Za-z0-9_-]+/tests/)",
    r"^(clusters|\.github|ci)/",
    r"secret|rbac|networkpolicy|polic|kustomiz|flux|sops|\.env$",
)]


class Refused(Exception):
    pass


# ---- pure: merge allowlist and gate -------------------------------------------------------------------------------------------
def path_allowed(path):
    """True when a changed path may be merged by the cron. Fail closed on anything odd."""
    if not path or path.startswith("/") or ".." in path.split("/") or "\\" in path:
        return False
    if any(d.search(path) for d in DENY):
        return False
    return any(a.search(path) for a in ALLOW)


def merge_blockers(pr, files, checks, ctx):
    """Every reason this PR may not be merged by this pass. An empty list is the only way to a merge.
    pr: GitHub pull object. files: GitHub /pulls/N/files entries. checks: {total, pending, conclusions} for the head sha.
    ctx: {no_merge, merges_today, merged_this_pass}."""
    why = []
    if ctx.get("no_merge"):
        why.append("no-merge switch is set")
    if pr.get("state") != "open":
        why.append("PR is not open")
    if pr.get("draft"):
        why.append("PR is a draft")
    if (pr.get("base") or {}).get("ref") != "main":
        why.append("base is not main")
    if not str((pr.get("head") or {}).get("ref", "")).startswith(BRANCH_PREFIX):
        why.append("branch is not %s*" % BRANCH_PREFIX)
    if not str(pr.get("title", "")).startswith(TITLE_PREFIX):
        why.append("title does not start with '%s'" % TITLE_PREFIX.strip())
    if not files:
        why.append("PR has no changed files")
    for f in files or []:
        name = f.get("filename", "")
        if f.get("status") not in ("added", "modified"):
            why.append("%s: status %s is not allowed" % (name, f.get("status")))
        if not path_allowed(name):
            why.append("%s: not on the merge allowlist" % name)
        prev = f.get("previous_filename")
        if prev and not path_allowed(prev):
            why.append("%s: renamed from a path not on the allowlist" % name)
    if checks.get("error"):
        why.append("checks unavailable (%s)" % checks["error"])
    elif checks.get("total", 0) == 0:
        why.append("no check runs on the head commit")
    if checks.get("pending", 0):
        why.append("%d check run(s) still pending" % checks["pending"])
    failed = [c for c in checks.get("conclusions", []) if c not in CHECK_PASS]
    if failed:
        why.append("check run(s) not passing: %s" % ", ".join(sorted(set(failed))))
    if ctx.get("merges_today", 0) >= MAX_MERGES_PER_DAY:
        why.append("daily merge cap (%d) reached" % MAX_MERGES_PER_DAY)
    if ctx.get("merged_this_pass", 0) >= MAX_MERGES_PER_PASS:
        why.append("one merge per pass")
    return why


# ---- pure: parsing of the raw data ----------------------------------------------------------------------------------------------
def parse_connect_status(line):
    """The HTTP status code from a proxy CONNECT reply such as 'HTTP/1.1 200 Connection established', or None."""
    parts = (line or "").split()
    if len(parts) >= 2 and parts[0].startswith("HTTP/") and parts[1].isdigit():
        return int(parts[1])
    return None


def flux_not_ready(items):
    out = []
    for k in items or []:
        conds = (k.get("status") or {}).get("conditions") or []
        ready = [c for c in conds if c.get("type") == "Ready"]
        if not ready or ready[-1].get("status") != "True":
            out.append(k.get("metadata", {}).get("name", "?"))
    return sorted(out)


def hermes_ready(pods):
    for p in pods or []:
        if (p.get("status") or {}).get("phase") != "Running":
            continue
        for c in (p.get("status") or {}).get("conditions") or []:
            if c.get("type") == "Ready" and c.get("status") == "True":
                return True
    return False


def owners(obj, kind):
    return [o for o in (obj.get("metadata", {}).get("ownerReferences") or []) if o.get("kind") == kind]


def pod_problem(pod):
    """A short reason when the pod is not Running or Completed (Succeeded), else None."""
    st = pod.get("status") or {}
    phase = st.get("phase", "")
    if phase == "Succeeded":
        return None
    if phase == "Running":
        for cs in st.get("containerStatuses") or []:
            reason = ((cs.get("state") or {}).get("waiting") or {}).get("reason")
            if reason:
                return reason
        return None
    if phase == "Failed":
        return "Error"
    return phase or "Unknown"


def _job_succeeded(job):
    return ((job.get("status") or {}).get("succeeded") or 0) >= 1


def _job_failed(job):
    return ((job.get("status") or {}).get("failed") or 0) >= 1 and not _job_succeeded(job)


def failed_job_targets(jobs, cronjobs, pods):
    """Names of Error pods that may be deleted in one namespace: the pod is Failed and owned by a Job, that Job is owned by a
    CronJob whose newest Job succeeded, and the Job is older than the CronJob's failedJobsHistoryLimit (newest kept)."""
    hist = {c["metadata"]["name"]: int((c.get("spec") or {}).get("failedJobsHistoryLimit", 1)) for c in cronjobs or []}
    by_cron = {}
    for j in jobs or []:
        for o in owners(j, "CronJob"):
            by_cron.setdefault(o["name"], []).append(j)
    stale = set()
    for cname, js in by_cron.items():
        js.sort(key=lambda j: j["metadata"].get("creationTimestamp", ""), reverse=True)
        if not _job_succeeded(js[0]):
            continue
        failed = [j["metadata"]["name"] for j in js if _job_failed(j)]
        stale.update(failed[hist.get(cname, 1):])
    out = []
    for p in pods or []:
        if (p.get("status") or {}).get("phase") != "Failed":
            continue
        if any(o["name"] in stale for o in owners(p, "Job")):
            out.append(p["metadata"]["name"])
    return sorted(out)


def deletable(pod, fix, ns):
    """Re-check of one pod right before a cluster fix deletes it. Only the classes below; never anything else."""
    meta = pod.get("metadata") or {}
    labels = meta.get("labels") or {}
    if fix == "delete-squid-pod":
        return ns == "egress-proxy" and labels.get("app.kubernetes.io/name") == "squid"
    if fix == "delete-failed-job-pods":
        return (pod.get("status") or {}).get("phase") == "Failed" and bool(owners(pod, "Job"))
    if fix == "delete-unenrolled-pods":
        return ns in NAMESPACES and bool(owners(pod, "ReplicaSet") or owners(pod, "StatefulSet") or owners(pod, "Job"))
    return False


def maintainer_status(entries, now):
    """(level, detail) from the newest maintainer run in its audit log. level is ok, warn or unknown."""
    runs = [e for e in entries or [] if e.get("event") == "run"]
    if not runs:
        return "unknown", "no maintainer run recorded"
    last = runs[-1]
    age = now - int(last.get("ts", 0))
    if age > MAINTAINER_STALE_SECONDS:
        return "warn", "last maintainer run was %d min ago (expected every 15)" % (age // 60)
    if last.get("status") == "failed":
        return "warn", "last maintainer run failed: %s" % str(last.get("reason", ""))[:160]
    return "ok", "last maintainer run %s" % last.get("status", "?")


def repo_work_failures(entries):
    """(failed, total) over the newest REPO_WORK_WINDOW repo-work runs."""
    runs = [e for e in entries or [] if e.get("kind") == "repo_work"][-REPO_WORK_WINDOW:]
    return sum(1 for e in runs if e.get("status") == "failed"), len(runs)


# ---- pure: findings and the plan -------------------------------------------------------------------------------------------------
def finding(key, status, detail, fix=None, targets=None):
    return {"key": key, "status": status, "detail": detail, "fix": fix, "targets": list(targets or [])}


def evaluate(raw):
    """Turn the collected raw data into findings. status is ok, warn or unknown. Pure."""
    now = raw["now"]
    out = []
    if raw.get("flux") is None:
        out.append(finding("flux", "unknown", "cannot list Flux kustomizations"))
    else:
        bad = flux_not_ready(raw["flux"])
        out.append(finding("flux", "warn" if bad else "ok", "not Ready: %s" % ", ".join(bad) if bad else "all kustomizations Ready"))
    if raw.get("hermes_pods") is None:
        out.append(finding("hermes", "unknown", "cannot list hermes pods"))
    else:
        ok = hermes_ready(raw["hermes_pods"])
        out.append(finding("hermes", "ok" if ok else "warn", "ready" if ok else "no Ready hermes pod"))
    for name in sorted(HTTP_CHECKS):
        code = (raw.get("http") or {}).get(name)
        good = code == 200
        out.append(finding(name, "ok" if good else "warn", "HTTP 200" if good else "health check returned %s" % code))
    line = raw.get("squid")
    code = parse_connect_status(line) if line and not str(line).startswith("error") else None
    squid_pods = [p for p in (raw.get("pods") or {}).get("egress-proxy") or [] if deletable(p, "delete-squid-pod", "egress-proxy")]
    if code == 200:
        out.append(finding("squid", "ok", "CONNECT %s through squid: 200" % SQUID_TARGET))
    else:
        targets = ["egress-proxy/" + p["metadata"]["name"] for p in squid_pods]
        out.append(finding("squid", "warn", "CONNECT %s through squid failed: %s" % (SQUID_TARGET, str(line)[:120]),
                           "delete-squid-pod" if targets else None, targets))
    level, detail = maintainer_status(raw.get("maintainer_entries"), now)
    out.append(finding("maintainer", level, detail))
    failed, total = repo_work_failures(raw.get("swarm_entries"))
    if total < REPO_WORK_WINDOW:
        out.append(finding("repo-work", "ok", "%d recent runs, too few to judge" % total))
    elif failed >= REPO_WORK_FAILED_MIN:
        out.append(finding("repo-work", "warn", "%d of the last %d repo-work runs failed" % (failed, total)))
    else:
        out.append(finding("repo-work", "ok", "%d of the last %d repo-work runs failed" % (failed, total)))
    out.append(finding("mesh", "unknown", "ztunnel enrolment not checked: the env-health Role has no pods/log (see README)"))
    for ns in NAMESPACES:
        pods = (raw.get("pods") or {}).get(ns)
        if pods is None:
            out.append(finding("pods-" + ns, "unknown", "cannot list pods in %s" % ns))
            continue
        bad = [(p["metadata"]["name"], pod_problem(p)) for p in pods if pod_problem(p)]
        if not bad:
            out.append(finding("pods-" + ns, "ok", "all pods Running or Completed"))
            continue
        targets = failed_job_targets((raw.get("jobs") or {}).get(ns) or [], (raw.get("cronjobs") or {}).get(ns) or [], pods)
        listed = ", ".join("%s (%s)" % b for b in bad[:10])
        out.append(finding("pods-" + ns, "warn", "not Running or Completed: %s" % listed,
                           "delete-failed-job-pods" if targets else None, ["%s/%s" % (ns, t) for t in targets]))
    return out


def plan(findings, open_keys, opened, now, max_prs=MAX_PRS_PER_PASS):
    """One pr action per warning, skipping findings that already have an open PR, had one in the cooldown, or past the cap.
    open_keys is None when the open PRs could not be listed: then nothing is opened."""
    actions = []
    prs = 0
    for f in findings:
        if f["status"] != "warn":
            continue
        key = f["key"]
        if open_keys is None:
            actions.append({"kind": "skip", "key": key, "why": "open PRs unknown; no PR opened"})
        elif key in open_keys:
            actions.append({"kind": "skip", "key": key, "why": "PR already open"})
        elif now - int(opened.get(key, 0)) < COOLDOWN_SECONDS:
            actions.append({"kind": "skip", "key": key, "why": "PR opened recently (cooldown)"})
        elif prs >= max_prs:
            actions.append({"kind": "skip", "key": key, "why": "per-pass PR cap"})
        else:
            prs += 1
            actions.append({"kind": "pr", "key": key, "detail": f["detail"], "fix": f["fix"], "targets": f["targets"]})
    return actions


def pr_key(title):
    return title[len(TITLE_PREFIX):].strip() if title.startswith(TITLE_PREFIX) else None


def finding_path(key, day):
    return "docs/health/%s-%s.md" % (day, re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-") or "finding")


def render_finding(key, detail, day, fix_result):
    return ("# Environment health finding: %s\n\n"
            "- Date (UTC): %s\n- Finding: %s\n- Fix: %s\n\n"
            "Opened by the env-health CronJob (deploy/hermes/jobs/env-health). The cron never changes code for a finding; "
            "a cluster fix is run only when the owner has enabled it, and this file records what happened.\n") % (
        key, day, detail, fix_result or "none (report only; owner decides)")


# ---- audit and state -------------------------------------------------------------------------------------------------------------
def redact(text):
    return re.sub(r"gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}", "[REDACTED]", text)


def audit(entry):
    os.makedirs(STATE, exist_ok=True)
    entry = dict(entry, ts=int(time.time()))
    fd = os.open(os.path.join(STATE, "audit.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, (redact(json.dumps(entry, sort_keys=True)) + "\n").encode())
    finally:
        os.close(fd)


def read_jsonl_tail(path, max_bytes=262144):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines[1:] if size > max_bytes else lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def load_state():
    try:
        with open(os.path.join(STATE, "state.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"opened": {}, "merges": {}}


def save_state(state):
    os.makedirs(STATE, exist_ok=True)
    tmp = os.path.join(STATE, "state.json.tmp")
    with open(tmp, "w") as f:
        json.dump(state, f, sort_keys=True)
    os.replace(tmp, os.path.join(STATE, "state.json"))


def today(now):
    return time.strftime("%Y-%m-%d", time.gmtime(now))


# ---- I/O: collectors -------------------------------------------------------------------------------------------------------------
def kube(method, path):
    with open(os.path.join(SA_DIR, "token")) as f:
        tok = f.read().strip()
    ctx = ssl.create_default_context(cafile=os.path.join(SA_DIR, "ca.crt"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(KUBE_API + path, method=method, headers={"Authorization": "Bearer " + tok, "Accept": "application/json"})
    with opener.open(req, timeout=30) as r:
        text = r.read().decode()
    return json.loads(text) if text else {}


def http_code(url):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "dsm-shai-env-health"}), timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, ValueError) as e:
        return "error: %s" % type(e).__name__


def squid_connect():
    try:
        s = socket.create_connection((SQUID_HOST, SQUID_PORT), timeout=20)
        try:
            s.sendall(("CONNECT %s HTTP/1.1\r\nHost: %s\r\n\r\n" % (SQUID_TARGET, SQUID_TARGET)).encode())
            return s.recv(4096).split(b"\r\n", 1)[0].decode("latin-1")
        finally:
            s.close()
    except OSError as e:
        return "error: %s" % type(e).__name__


def safe(fn):
    try:
        return fn()
    except (OSError, ValueError, KeyError, urllib.error.URLError) as e:
        sys.stderr.write("collector failed: %s: %s\n" % (type(e).__name__, redact(str(e))[:160]))
        return None


def collect(now):
    raw = {"now": now, "mesh": None}
    raw["flux"] = safe(lambda: kube("GET", "/apis/kustomize.toolkit.fluxcd.io/v1/namespaces/flux-system/kustomizations")["items"])
    sel = urllib.parse.quote("app.kubernetes.io/name=hermes,!app.kubernetes.io/component")
    raw["hermes_pods"] = safe(lambda: kube("GET", "/api/v1/namespaces/hermes/pods?labelSelector=" + sel)["items"])
    raw["http"] = {name: http_code(url) for name, url in HTTP_CHECKS.items()}
    raw["squid"] = squid_connect()
    raw["maintainer_entries"] = read_jsonl_tail(os.path.join(MAINT_STATE, "audit.jsonl"))
    raw["swarm_entries"] = read_jsonl_tail(os.path.join(SWARM_STATE, "audit.jsonl"))
    raw["pods"], raw["jobs"], raw["cronjobs"] = {}, {}, {}
    for ns in NAMESPACES:
        raw["pods"][ns] = safe(lambda ns=ns: kube("GET", "/api/v1/namespaces/%s/pods" % ns)["items"])
        raw["jobs"][ns] = safe(lambda ns=ns: kube("GET", "/apis/batch/v1/namespaces/%s/jobs" % ns)["items"])
        raw["cronjobs"][ns] = safe(lambda ns=ns: kube("GET", "/apis/batch/v1/namespaces/%s/cronjobs" % ns)["items"])
    return raw


# ---- I/O: GitHub ---------------------------------------------------------------------------------------------------------------------
def gh(method, path, body=None):
    tok = os.environ.get("GITHUB_TOKEN", "")
    if not tok:
        raise Refused("GITHUB_TOKEN is not set (hermes-github secret)")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(GITHUB_API + path, data=data, method=method, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "dsm-shai-env-health",
        "Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode()
    return json.loads(text) if text else {}


def list_open_env_prs():
    return [p for p in gh("GET", "/repos/%s/pulls?state=open&per_page=100" % REPO) if str(p.get("title", "")).startswith(TITLE_PREFIX)]


def wait_checks(sha, deadline):
    """Poll the check runs of one commit until none is pending or the deadline passes."""
    while True:
        try:
            runs = gh("GET", "/repos/%s/commits/%s/check-runs?per_page=100" % (REPO, sha)).get("check_runs", [])
        except (urllib.error.URLError, OSError, Refused) as e:
            return {"total": 0, "pending": 0, "conclusions": [], "error": type(e).__name__}
        pending = sum(1 for r in runs if r.get("status") != "completed")
        if not pending or time.time() >= deadline:
            return {"total": len(runs), "pending": pending,
                    "conclusions": [r.get("conclusion") or "none" for r in runs if r.get("status") == "completed"]}
        time.sleep(CHECK_POLL_SECONDS)


def open_pr(action, now, fix_result):
    base = gh("GET", "/repos/%s/git/ref/heads/main" % REPO)["object"]["sha"]
    branch = BRANCH_PREFIX + re.sub(r"[^a-z0-9]+", "-", action["key"].lower()).strip("-") + "-" + time.strftime("%Y%m%d%H%M", time.gmtime(now))
    gh("POST", "/repos/%s/git/refs" % REPO, {"ref": "refs/heads/" + branch, "sha": base})
    path = finding_path(action["key"], today(now))
    content = base64.b64encode(render_finding(action["key"], action["detail"], today(now), fix_result).encode()).decode()
    gh("PUT", "/repos/%s/contents/%s" % (REPO, path), {"message": TITLE_PREFIX + action["key"], "content": content, "branch": branch})
    body = ("Opened by the env-health CronJob. Finding: %s\n\nFix: %s\n\nThe cron merges this PR only if every changed file is on "
            "the docs/health allowlist and the checks pass. Anything else stays open for the owner.") % (action["detail"], fix_result or "none")
    pr = gh("POST", "/repos/%s/pulls" % REPO, {"title": TITLE_PREFIX + action["key"], "head": branch, "base": "main", "body": body})
    try:
        gh("POST", "/repos/%s/issues/%d/labels" % (REPO, pr["number"]), {"labels": [LABEL]})
    except (urllib.error.URLError, OSError, Refused):
        pass
    return pr.get("html_url", "")


# ---- I/O: cluster fixes -----------------------------------------------------------------------------------------------------------------
def cluster_fix(action, enabled):
    """Run one known fix class, or say why it did not run. Deletes only pods that deletable() accepts."""
    fix, targets = action["fix"], action["targets"]
    if not enabled:
        return "blocked: owner-only (ENVHEALTH_CLUSTER_FIXES is not 1; the env-health Role has no delete verb); targets %s" % ", ".join(targets)
    done, skipped = [], []
    for t in targets:
        ns, name = t.split("/", 1)
        try:
            pod = kube("GET", "/api/v1/namespaces/%s/pods/%s" % (ns, name))
            if not deletable(pod, fix, ns):
                skipped.append(t)
                continue
            kube("DELETE", "/api/v1/namespaces/%s/pods/%s" % (ns, name))
            done.append(t)
        except (urllib.error.URLError, OSError, ValueError) as e:
            skipped.append("%s (%s)" % (t, type(e).__name__))
    result = "deleted %s; skipped %s" % (", ".join(done) or "none", ", ".join(skipped) or "none")
    if fix == "delete-squid-pod" and done:
        time.sleep(90)
        result += "; recheck: squid CONNECT %s" % (parse_connect_status(squid_connect()) or "no answer")
    return result


# ---- the pass ---------------------------------------------------------------------------------------------------------------------------
def merge_one(state, now):
    """At most one merge per pass, for the oldest env-health PR whose gate is clear. Returns (number, url) or None."""
    day = today(now)
    merged_today = (state.get("merges") or {}).get(day, 0)
    deadline = time.time() + CHECK_WAIT_SECONDS
    for p in sorted(list_open_env_prs(), key=lambda p: p["number"]):
        checks = wait_checks(p["head"]["sha"], deadline)
        files = gh("GET", "/repos/%s/pulls/%d/files?per_page=100" % (REPO, p["number"]))
        why = merge_blockers(p, files, checks, {"no_merge": False, "merges_today": merged_today, "merged_this_pass": 0})
        if why:
            print("not merged #%d: %s" % (p["number"], "; ".join(why)[:400]))
            continue
        cur = gh("GET", "/repos/%s/pulls/%d" % (REPO, p["number"]))
        if cur.get("head", {}).get("sha") != p["head"]["sha"] or cur.get("state") != "open":
            print("not merged #%d: head moved since the gate" % p["number"])
            continue
        gh("PUT", "/repos/%s/pulls/%d/merge" % (REPO, p["number"]), {"sha": p["head"]["sha"], "merge_method": "squash"})
        try:
            gh("DELETE", "/repos/%s/git/refs/heads/%s" % (REPO, p["head"]["ref"]))
        except (urllib.error.URLError, OSError, Refused):
            pass
        state.setdefault("merges", {})[day] = merged_today + 1
        return p["number"], p.get("html_url", "")
    return None


def run_pass(argv):
    dry = "--dry-run" in argv
    os.makedirs(STATE, exist_ok=True)
    if os.path.exists(os.path.join(HERMES_HOME, "ESTOP")) or os.path.exists(os.path.join(STATE, "disabled")):
        audit({"event": "pass", "status": "skipped", "reason": "kill switch"})
        print("skipped: kill switch (ESTOP or envhealth/disabled)")
        return 0
    if REPO not in REPO_ALLOWLIST:
        audit({"event": "pass", "status": "refused", "reason": "repo not on the allowlist"})
        print("refused: %s is not on the allowlist" % REPO, file=sys.stderr)
        return 2
    now = int(time.time())
    raw = collect(now)
    findings = evaluate(raw)
    state = load_state()
    has_token = bool(os.environ.get("GITHUB_TOKEN"))
    open_keys = None
    if has_token:
        try:
            open_keys = {pr_key(p["title"]) for p in list_open_env_prs()}
        except (urllib.error.URLError, OSError, Refused, ValueError) as e:
            print("open PRs unknown (%s)" % type(e).__name__, file=sys.stderr)
    actions = plan(findings, open_keys, state.get("opened", {}), now)
    cluster_enabled = os.environ.get("ENVHEALTH_CLUSTER_FIXES") == "1"
    done = []
    for a in actions:
        if a["kind"] != "pr":
            done.append({"key": a["key"], "result": "skipped: " + a["why"]})
            continue
        if dry:
            done.append({"key": a["key"], "result": "dry-run: would open a PR"})
            continue
        fix_result = cluster_fix(a, cluster_enabled) if a["fix"] in CLUSTER_FIXES else None
        try:
            url = open_pr(a, now, fix_result)
            state.setdefault("opened", {})[a["key"]] = now
            done.append({"key": a["key"], "result": "PR " + (url or "opened"), "fix": fix_result})
        except (urllib.error.URLError, OSError, Refused, KeyError, ValueError) as e:
            done.append({"key": a["key"], "result": "PR failed: %s" % type(e).__name__, "fix": fix_result})
    merged = None
    no_merge = os.path.exists(os.path.join(STATE, "no-merge"))
    if not dry and has_token and not no_merge:
        try:
            merged = merge_one(state, now)
        except (urllib.error.URLError, OSError, Refused, KeyError, ValueError) as e:
            done.append({"key": "merge", "result": "merge pass failed: %s" % type(e).__name__})
    elif no_merge:
        done.append({"key": "merge", "result": "skipped: no-merge switch"})
    if not dry:
        save_state(state)
    lines = ["%s %s: %s" % (f["status"].upper(), f["key"], f["detail"]) for f in findings]
    problems = sum(1 for f in findings if f["status"] == "warn")
    summary = "%s problems=%d merged=%s" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), problems,
                                             ("#%d" % merged[0]) if merged else "none")
    if not dry:
        audit({"event": "pass", "status": "problems" if problems else "ok", "dry_run": dry,
               "findings": [{k: f[k] for k in ("key", "status", "detail")} for f in findings],
               "actions": done, "merged": merged[0] if merged else None})
        os.makedirs(STATE, exist_ok=True)
        with open(os.path.join(STATE, "last-summary.txt"), "w") as f:
            f.write("\n".join([summary] + lines) + "\n")
        with open(os.path.join(STATE, "summary.log"), "a") as f:
            f.write(summary + "\n")
    print(summary)
    for line in lines:
        print("  " + redact(line))
    for d in done:
        print("  action %s: %s" % (d["key"], redact(d["result"] + ((" | fix: " + d["fix"]) if d.get("fix") else ""))))
    return 0


def main(argv):
    try:
        return run_pass(argv)
    except (Refused, urllib.error.URLError, OSError, KeyError, ValueError) as e:
        audit({"event": "pass", "status": "failed", "reason": redact("%s: %s" % (type(e).__name__, e))[:200]})
        print("env-health pass failed: %s" % type(e).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
