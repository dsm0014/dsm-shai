"""What an automated pull request may contain, and the GitHub call the maintainer makes. A script decides, never a model.
These rules came from the swarm engine, which was removed in spec 28 step 2; the maintainer's gates are the only user left."""
import json, os, re, subprocess, urllib.request
import lib

# The maintainer's own code is forbidden too: the gates may not be changed by a pull request that the gates judge.
FORBIDDEN_PREFIXES = (".github/", "ci/", "deploy/secrets/", "deploy/hermes/jobs/repo-maintainer", "deploy/hermes/jobs/swarm",
                      "deploy/hermes/jobs/claude-haiku", ".git/")
FORBIDDEN_NAMES = ("CLAUDE.md", ".sops.yaml")
# Every task marker, in one place so the gates, the demotion and the lint agree.
MARKER = r"\[swarm(?:-deploy|-skill(?::([a-z0-9][a-z0-9-]{0,40}))?)?\]"
PATH_RE = re.compile(r"`([A-Za-z0-9_.][A-Za-z0-9_./-]*)`")
NEVER_WORKER_PATHS = (".specter/tasklist.md",)
BARE_NAMES = ("Makefile", "Dockerfile", "LICENSE")


def forbidden(path):
    return path.startswith(FORBIDDEN_PREFIXES) or path.endswith(".sops.yaml") or os.path.basename(path) in FORBIDDEN_NAMES or ".." in path.split("/")


def deploy_class(path):
    """Manifests, mesh or egress config: allowed only for tasks marked [swarm-deploy]."""
    if not path.startswith("deploy/") or path.endswith(".md"):
        return False  # specs, docs, READMEs and the task list are never deploy config, even when their path says "istio"
    return path.endswith((".yaml", ".yml")) or "istio" in path or "egress" in path or "networkpolicy" in path.lower()


def api(method, path, body=None, raw=False):
    base = os.environ.get("SWARM_GITHUB_API", "https://api.github.com")
    h = {"Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json", "User-Agent": "dsm-shai-swarm"}
    tok = os.environ.get("GITHUB_TOKEN", "")
    if tok:
        h["Authorization"] = "Bearer " + tok
    data = json.dumps(body).encode() if body is not None else None
    if data:
        h["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(base + path, data=data, method=method, headers=h), timeout=60) as r:
        text = r.read().decode()
    return text if raw else (json.loads(text) if text else {})


def paths_in(text):
    """Backtick tokens that look like repo paths: contain a slash or a file extension, no wildcard or space."""
    out = []
    for m in PATH_RE.findall(text):
        if m.startswith(("http", "make", "git ")):
            continue
        if m.endswith("/"):
            continue  # a directory is not a file
        if ("/" in m or m in BARE_NAMES or re.search(r"\.[A-Za-z0-9]{1,5}$", m)) and ".." not in m.split("/") and not m.startswith("/"):
            if m not in out and m not in NEVER_WORKER_PATHS:
                out.append(m)
    return out


def _tail(text, n=12):
    lines = [l for l in (text or "").splitlines() if l.strip()]
    return "\n".join(lines[-n:])


def evidence(workdir, files, cmd, result):
    """What the maintainer ran in its clone of the pull request head, with exit codes and output, for the reviewer. A bare
    "passed" gave the reviewer nothing to check: it closed attempt after attempt for lacking a run. A new check
    script (scripts/check-*.py or .sh) is also run on its own, from the repository root. Redacted and bounded."""
    parts = []
    if cmd and result is not None:
        parts.append("$ %s\n[exit %d]\n%s" % (cmd, result.returncode, _tail(result.stdout + result.stderr)))
    for f in files:
        if not re.match(r"^scripts/check-[^/]+\.(py|sh)$", f) or not os.path.exists(os.path.join(workdir, f)):
            continue
        argv = ["python3", "-I", f] if f.endswith(".py") else ["bash", f]
        try:
            r = subprocess.run(argv, cwd=workdir, capture_output=True, text=True, timeout=120)
            parts.append("$ %s\n[exit %d]\n%s" % (" ".join(argv), r.returncode, _tail(r.stdout + r.stderr, 10)))
        except subprocess.TimeoutExpired:
            parts.append("$ %s\n[timed out after 120 s]" % " ".join(argv))
    return lib.redact("\n\n".join(parts))[:3000]


MAX_FOLLOWUPS = 2     # new [swarm] lines one change may add to the task list
FOLLOWUP_LINE = re.compile(r"^- \[ \] \[swarm\] \*\*[^*\n]{3,80}:\*\* .{20,}$")


def followup_paths(line):
    return re.findall(r"`([^`]+)`", line)


def followup_problem(line):
    """Why a proposed follow-up task line may not be queued ('' when it may): the queue's own format, 1 to 3 paths an
    automated change may edit. The caller checks that the paths exist."""
    line = line.strip()
    if not FOLLOWUP_LINE.match(line):
        return "not a [swarm] task line in the queue format"
    if "[swarm-deploy]" in line or "[needs-owner]" in line:
        return "marked deploy or owner-only"
    paths = followup_paths(line)
    if not 1 <= len(paths) <= 3:
        return "must name 1 to 3 files"
    for p in paths:
        if forbidden(p) or deploy_class(p):
            return "names a forbidden or deploy-class path: %s" % p
    return ""
