"""The health checks of spec 27. Each check returns results; the watchdog decides what to do with them. Nothing here changes anything.

A result has a key (stable between runs, it names the fault), a status and a detail, and may have a fix (a key of repairs.REPAIRS) or an
owner command. Status is one of:
  ok              checked, fine
  broken          checked, not fine
  not_configured  the owner has not set this part up yet (a secret or an account is missing). Never an alert
  off             turned off on purpose (paused, graphics card freed)
  starting        a rollout is under way
  unknown         the check itself could not run
The rules for pods, Flux and CronJobs, and the calls through the mesh, come from the env-health job, which this replaced (spec 28 step 2).
"""
import calendar
import json
import os
import re
import shutil
import time

import common
from common import DAY, HOUR, STATE, CONF, age_text, run

OK, BROKEN, NOT_CONFIGURED, OFF, STARTING, UNKNOWN = "ok", "broken", "not_configured", "off", "starting", "unknown"

# Deployments that the watchdog may restart. Nothing that holds a database (Postgres, Prometheus), nothing of Flux, Istio or k3s.
RESTARTABLE = {"hermes/hermes", "hermes/hermes-next", "hermes/hermes-tasks", "hermes/realm", "openviking/openviking", "litellm/litellm",
               "ollama/ollama", "egress-proxy/squid", "monitoring/gpu-exporter", "ops/canary"}
MODEL_SERVERS = {"ollama/ollama", "llamacpp/chat"}       # not ready on purpose after scripts/gpu.sh off (spec 25)
# A restart cannot help these: the pod cannot even be created from its manifest.
NO_RESTART_REASONS = ("ImagePullBackOff", "ErrImagePull", "InvalidImageName", "ErrImageNeverPull", "CreateContainerConfigError",
                      "CreateContainerError", "Pending", "Unschedulable")
CRON_MAX_GAP = {"hermes/repo-maintainer": HOUR, "litellm/litellm-key-reconcile": 2 * HOUR,
                "ollama/ollama-embed-pin": HOUR}
ADVISORY_CRONJOBS = ("openviking-extraction-watch",)     # a failed run reports past data, not a broken cluster
MIN_FREE_GB = {"/": 50, "/mnt/c": 30}                    # the backup refuses to run below 20 GB on C:
BACKUP_MAX_AGE, DRILL_MAX_AGE, HEARTBEAT_MAX_AGE = 26 * HOUR, 35 * DAY, 10 * 60
MODEL_STUCK_AFTER = 15 * 60
LOGIN_WARN_DAYS = 5
# Two parts that do nothing, for the monthly fire drill (drill.py). The watchdog repairs them even in report-only mode: that is the drill.
CANARY_UNIT = "dsm-shai-canary.service"
CANARIES = ("unit:" + CANARY_UNIT, "service:ops/canary")
# (deployment, the listener it may use): who can test the egress proxy, in this order. Never hermes-next: that is the owner's private chat,
# and the watchdog only looks at whether its pod is ready.
PROXY_CLIENTS = (("hermes", 3128), ("hermes-tasks", 3130))
PROXY_TEST = """import socket
try:
    s = socket.create_connection(("squid.egress-proxy.svc", %d), 8); s.settimeout(15)
    s.sendall(b"CONNECT api.github.com:443 HTTP/1.1\\r\\nHost: api.github.com:443\\r\\n\\r\\n")
    print(s.recv(200).decode("latin-1").splitlines()[0][:120])
except Exception as e:
    print("error: " + type(e).__name__)
"""

# (Deployment, its health address): called from the live Hermes pod, as env-health did. A pod can be ready and still refuse its callers, because
# the kubelet's own probe does not go through the mesh policy or the Service.
CALLED_FROM_HERMES = (("openviking/openviking", "http://openviking.openviking.svc:1933/health"),
                      ("litellm/litellm", "http://litellm.litellm.svc:4000/health/liveliness"))
STOP_FILES = ("ESTOP", "claude-haiku/disabled", "maintainer/disabled")
FROM_HERMES = """import json, os, urllib.error, urllib.request
ask = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def status(url):
    try:
        return ask.open(url, timeout=8).status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return type(e).__name__
home = os.environ.get("HERMES_HOME", "/opt/data")
print(json.dumps({"http": {n: status(u) for n, u in %r}, "stops": [f for f in %r if os.path.exists(os.path.join(home, f))]}))
"""


def result(key, status, detail, fix=None, owner=None):
    return {"key": key, "status": status, "detail": common.redact(detail)[:300], "fix": fix, "owner": owner}


def parse_time(text):
    """Seconds since 1970 of the time at the start of the text, or None. Without an offset it is UTC. `kubectl logs --timestamps` writes
    local time with an offset; ignoring that made every reply of the model look stuck for 6 hours (2027-01-01)."""
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(?:([+-])(\d\d):?(\d\d))?", str(text))
    if not m:
        return None
    try:
        at = calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return None
    offset = (int(m.group(3)) * 3600 + int(m.group(4)) * 60) * (-1 if m.group(2) == "-" else 1) if m.group(2) else 0
    return at - offset


def read_time(name):
    """Time from a state file written by `date -Is` (with a UTC offset), or None."""
    import datetime
    try:
        with open(common.path(name), encoding="utf-8") as f:
            return datetime.datetime.fromisoformat(f.read().strip()).timestamp()
    except (OSError, ValueError):
        return None


# ---- cluster -------------------------------------------------------------------------------------------------------------------------
def kube(*args, timeout=30):
    """Parsed JSON, or None when the API gave no answer."""
    code, out, _ = run(["kubectl", "--request-timeout=20s", *args, "-o", "json"], timeout)
    try:
        return json.loads(out) if code == 0 else None
    except ValueError:
        return None


def pod_problem(pod):
    """(reason, message) when the pod is broken now, else None. A Failed pod with a controller is a leftover: it was replaced."""
    st = pod.get("status") or {}
    phase = st.get("phase", "")
    if phase == "Succeeded":
        return None
    if phase == "Failed":
        return None if pod["metadata"].get("ownerReferences") else ("Failed", str(st.get("message", "")))
    for cs in (st.get("initContainerStatuses") or []) + (st.get("containerStatuses") or []):
        waiting = (cs.get("state") or {}).get("waiting") or {}
        if waiting.get("reason") and waiting["reason"] not in ("PodInitializing", "ContainerCreating"):
            last = (cs.get("lastState") or {}).get("terminated") or {}
            more = " (last exit code %s, %s restarts)" % (last.get("exitCode"), cs.get("restartCount")) if last else ""
            return waiting["reason"], str(waiting.get("message", ""))[:150] + more
    if phase != "Running":
        cond = [c for c in st.get("conditions") or [] if c.get("status") == "False" and c.get("message")]
        return phase or "Unknown", str(cond[0]["message"]) if cond else ""
    if any(c.get("type") == "Ready" and c.get("status") == "False" for c in st.get("conditions") or []):
        return "NotReady", "running but not ready"
    return None


def owner_of(pod):
    """("Deployment", name) for a pod made by a Deployment, else the direct owner."""
    refs = pod["metadata"].get("ownerReferences") or []
    if not refs:
        return None, pod["metadata"]["name"]
    kind, name = refs[0].get("kind"), refs[0].get("name", "")
    return ("Deployment", name.rpartition("-")[0]) if kind == "ReplicaSet" else (kind, name)


def gpu_off():
    return os.path.exists(common.path("gpu-off"))


def live_pod(items, ns, deployment):
    """Name of the Deployment's running pod. `kubectl exec deploy/x` may pick a finished CronJob pod that shares the labels."""
    for p in items or []:
        if p["kind"] == "Pod" and p["metadata"]["namespace"] == ns and owner_of(p) == ("Deployment", deployment) and (p.get("status") or {}).get("phase") == "Running":
            return p["metadata"]["name"]
    return None


def check_workloads(items):
    """One result per broken Deployment, StatefulSet or DaemonSet, and one summary when all are fine."""
    pods = [i for i in items if i["kind"] == "Pod"]
    problems = {}
    for p in pods:
        kind, name = owner_of(p)
        if kind == "Job":
            continue                                     # judged by its CronJob
        bad = pod_problem(p)
        if bad:
            problems.setdefault((p["metadata"]["namespace"], kind, name), bad)
    out, count = [], 0
    for w in items:
        if w["kind"] not in ("Deployment", "StatefulSet", "DaemonSet"):
            continue
        count += 1
        ns, name, st = w["metadata"]["namespace"], w["metadata"]["name"], w.get("status") or {}
        full, key = ns + "/" + name, "service:%s/%s" % (ns, name)
        bad = problems.pop((ns, w["kind"], name), None)
        if w["kind"] == "DaemonSet":
            want, have = st.get("desiredNumberScheduled", 0), st.get("numberReady", 0)
        else:
            want, have = (w.get("spec") or {}).get("replicas", 1), st.get("readyReplicas", 0) or 0
        if want == 0 and full in RESTARTABLE:
            out.append(result(key, BROKEN, "%s is scaled to zero" % full, None, "kubectl -n %s scale deploy/%s --replicas=1" % (ns, name)))
        elif have < want and full in MODEL_SERVERS and gpu_off():
            out.append(result(key, OFF, full + " takes no requests: the graphics card was freed with /gpu off"))
        elif have < want:
            rolling = any(c.get("type") == "Progressing" and c.get("status") == "True" and c.get("reason") in ("ReplicaSetUpdated", "NewReplicaSetCreated")
                          for c in st.get("conditions") or [])
            reason, message = bad or ("NotReady", "no pod is ready")
            fix = "restart " + full if w["kind"] == "Deployment" and full in RESTARTABLE and reason not in NO_RESTART_REASONS else None
            detail = "%s: %s %s" % (full, reason, message)
            out.append(result(key, STARTING if rolling and reason in ("NotReady", "Pending") else BROKEN, detail, fix,
                              None if fix else "kubectl -n %s describe pod; kubectl -n %s logs deploy/%s --tail=50" % (ns, ns, name)))
    for (ns, kind, name), (reason, message) in sorted(problems.items(), key=str):
        if kind is None and not name.startswith("backup-"):
            out.append(result("pod:%s/%s" % (ns, name), BROKEN, "%s/%s: %s %s" % (ns, name, reason, message), None, "kubectl -n %s describe pod %s" % (ns, name)))
    return out or [result("pods", OK, "%d services ready" % count)]


def check_jobs(items, now):
    jobs = [i for i in items if i["kind"] == "Job"]
    out = []
    for c in (i for i in items if i["kind"] == "CronJob"):
        ns, name = c["metadata"]["namespace"], c["metadata"]["name"]
        key = "cron:%s/%s" % (ns, name)
        mine = [j for j in jobs if j["metadata"]["namespace"] == ns and any(o.get("name") == name for o in j["metadata"].get("ownerReferences") or [])]
        done = sorted((j for j in mine if not (j.get("status") or {}).get("active") and ((j["status"].get("succeeded") or j["status"].get("failed")))),
                      key=lambda j: j["metadata"].get("creationTimestamp", ""))
        last = parse_time((c.get("status") or {}).get("lastScheduleTime"))
        limit = CRON_MAX_GAP.get(ns + "/" + name)
        if (c.get("spec") or {}).get("suspend"):
            out.append(result(key, OFF, "%s/%s is suspended" % (ns, name)))
        elif done and not done[-1]["status"].get("succeeded") and name not in ADVISORY_CRONJOBS:
            out.append(result(key, BROKEN, "the last run of %s/%s failed" % (ns, name), None, "kubectl -n %s logs job/%s" % (ns, done[-1]["metadata"]["name"])))
        elif limit and last and now - last > limit:
            out.append(result(key, BROKEN, "%s/%s last started %s ago" % (ns, name, age_text(now - last)), None, "kubectl -n %s describe cronjob %s" % (ns, name)))
    for j in jobs:
        ns, name, started = j["metadata"]["namespace"], j["metadata"]["name"], parse_time((j.get("status") or {}).get("startTime"))
        limit = max((j.get("spec") or {}).get("activeDeadlineSeconds") or 0, 2 * HOUR)
        if (j.get("status") or {}).get("active") and started and now - started > limit + 600:
            # Clearing it means deleting it, and that is never automatic.
            out.append(result("job:%s/%s" % (ns, name), BROKEN, "job %s/%s has been running for %s" % (ns, name, age_text(now - started)), None,
                              "kubectl -n %s delete job %s" % (ns, name)))
    return out or [result("jobs", OK, "CronJobs run on time")]


def check_flux(items):
    out = []
    for o in items:
        kind, ns, name = o["kind"], o["metadata"]["namespace"], o["metadata"]["name"]
        short = {"Kustomization": "kustomization", "HelmRelease": "helmrelease", "GitRepository": "source git"}[kind]
        key, label = "flux:%s/%s" % (kind.lower(), name), "%s %s" % (kind, name)
        if (o.get("spec") or {}).get("suspend"):
            out.append(result(key, BROKEN, label + " is suspended, so git changes are not applied", None, "flux resume %s %s -n %s" % (short, name, ns)))
            continue
        ready = [c for c in (o.get("status") or {}).get("conditions") or [] if c.get("type") == "Ready"]
        message = str(ready[-1].get("message", "")) if ready else "no Ready condition"
        if ready and ready[-1].get("status") == "True":
            continue
        if name in ("inference", "llamacpp") and gpu_off():
            out.append(result(key, OFF, label + " waits: the graphics card was freed with /gpu off"))
        elif re.search(r"dependency|in progress", message, re.I) or (ready and ready[-1].get("status") == "Unknown"):
            out.append(result(key, STARTING, label + ": " + message))       # a stage that only waits is a symptom, not a fault
        else:
            out.append(result(key, BROKEN, label + ": " + message, "flux %s %s %s" % (short.replace(" ", "-"), ns, name)))
    return out or [result("flux", OK, "%d objects applied" % len(items))]


def check_mesh():
    import mesh
    try:
        found = mesh.live_gaps()
    except Exception as e:                               # any failure here means "cannot tell", never "not enrolled"
        return [result("mesh", UNKNOWN, "mesh enrolment: %s" % e)]
    if found is None:
        return [result("mesh", NOT_CONFIGURED, "no ztunnel in this cluster")]
    missing, total = found
    out = []
    for p in missing:
        kind, name = owner_of(p)
        full = p["metadata"]["namespace"] + "/" + name
        fix = "restart " + full if kind == "Deployment" and full in RESTARTABLE else None
        out.append(result("mesh:" + full, BROKEN, "%s is not in the mesh, so other pods refuse it" % full, fix, None if fix else "make mesh-enrolment-fix"))
    return out or [result("mesh", OK, "%d pods enrolled" % total)]


# ---- egress proxy --------------------------------------------------------------------------------------------------------------------
def judge_proxy(line, host_online):
    m = re.match(r"HTTP/\S+ (\d{3})", line or "")
    code = int(m.group(1)) if m else None
    if code == 200:
        return result("squid", OK, "the egress proxy reaches GitHub")
    if code == 403:
        return result("squid", BROKEN, "the egress proxy refuses api.github.com (403): its allowlist or the mesh policy changed", None, "compare deploy/istio/egress/ with the last change")
    if not host_online:
        return result("squid", UNKNOWN, "no internet: this PC cannot reach GitHub either")
    return result("squid", BROKEN, "the egress proxy does not pass traffic (%s)" % (line or "no answer")[:80], "restart egress-proxy/squid")


def check_proxy(items):
    for deploy, port in PROXY_CLIENTS:
        pod = live_pod(items, "hermes", deploy)
        if not pod:
            continue
        code, out, _ = run(["kubectl", "-n", "hermes", "exec", "-i", pod, "-c", "hermes", "--", "python3", "-I", "-"], 45, PROXY_TEST % port)
        if code == 0 and out.strip():
            line = out.strip().splitlines()[-1]
            online = "200" in line or run(["curl", "-sS", "-m", "10", "-o", "/dev/null", "https://api.github.com/zen"], 15)[0] == 0
            return [judge_proxy(line, online)]
    return [result("squid", UNKNOWN, "no Hermes pod is up to test the egress proxy from")]


def judge_from_hermes(answer, called):
    out = []
    for name in called:
        code = answer["http"].get(name)
        if code != 200:
            out.append(result("call:" + name, BROKEN, "%s is ready but does not answer Hermes (%s)" % (name, code), None,
                              "compare deploy/istio/policies/ with the last change; kubectl -n %s logs deploy/%s --tail=50" % tuple(name.split("/"))))
    if called and not out:
        out.append(result("calls", OK, "Hermes reaches " + ", ".join(n.split("/")[1] for n in called)))
    if answer["stops"]:
        out.append(result("kill-switch", OFF, "stop file set in the live Hermes: " + ", ".join(answer["stops"]), None, "make hermes-resume, or remove the file in /opt/data"))
    return out


def check_from_hermes(items):
    """What only a pod in the mesh can see. A Deployment that is not ready is left to check_workloads, and the live Hermes may be gone one day."""
    up = {d["metadata"]["namespace"] + "/" + d["metadata"]["name"] for d in items if d["kind"] == "Deployment" and (d.get("status") or {}).get("readyReplicas")}
    pod = live_pod(items, "hermes", "hermes")
    if not pod:
        return []
    called = [(n, u) for n, u in CALLED_FROM_HERMES if n in up]
    code, out, _ = run(["kubectl", "-n", "hermes", "exec", "-i", pod, "-c", "hermes", "--", "python3", "-I", "-"], 45, FROM_HERMES % (called, STOP_FILES))
    try:
        answer = json.loads(out.strip().splitlines()[-1]) if code == 0 else None
    except (ValueError, IndexError):
        answer = None
    if answer is None:
        return [result("calls", UNKNOWN, "the live Hermes pod cannot be asked")]
    return judge_from_hermes(answer, [n for n, _ in called])


# ---- model ---------------------------------------------------------------------------------------------------------------------------
def stuck_task(log, now):
    """Seconds since the last sign of life of an Ollama generation that started and did not end, or None.
    The log is read with --timestamps. The embedding model writes to the same log, so each task is followed by its number."""
    last, model_restarted = {}, None
    for line in log.splitlines():
        at = parse_time(line)
        if at is None:
            continue
        if "starting runner" in line or "llama-server started" in line:
            model_restarted = at
        m = re.search(r"task (\d+) \|", line)
        if not m:
            continue
        if "processing task" in line or m.group(1) in last:
            last[m.group(1)] = at
        if "stop processing" in line or "cancel task" in line:
            last.pop(m.group(1), None)
    open_tasks = [at for at in last.values() if model_restarted is None or at >= model_restarted]
    return now - max(open_tasks) if open_tasks else None


def check_model(items, now):
    if gpu_off():
        return [result("model", OFF, "the graphics card was freed with /gpu off")]
    if not any(i["kind"] == "Deployment" and i["metadata"]["namespace"] == "ollama" and i["metadata"]["name"] == "ollama" for i in items):
        return [result("model", NOT_CONFIGURED, "no Ollama deployment")]
    pod = live_pod(items, "ollama", "ollama")
    if not pod:
        return [result("model", UNKNOWN, "no running model server")]
    code, log, _ = run(["kubectl", "-n", "ollama", "logs", pod, "--timestamps", "--since=45m"], 30)
    if code:
        return [result("model", UNKNOWN, "cannot read the model server's log")]
    return [judge_model(log, now)]


def judge_model(log, now):
    silent = stuck_task(log, now)
    if silent is not None and silent > MODEL_STUCK_AFTER:
        return result("model", BROKEN, "the model has been working on one reply for %s without progress" % age_text(silent), "unload-model")
    recent = [l for l in log.splitlines() if re.search(r'POST\s+"/(api/(chat|generate)|v1/chat/completions)"', l) and now - (parse_time(l) or 0) < 1800]
    failed = [l for l in recent if re.search(r"\| 5\d\d \|", l)]
    if len(failed) >= 3 and len(failed) == len(recent):
        return result("model", BROKEN, "all %d model calls of the last 30 minutes failed" % len(failed), "unload-model")
    return result("model", OK, "busy" if silent is not None else "idle or answering")


# ---- host ----------------------------------------------------------------------------------------------------------------------------
def check_disk():
    out = []
    for place, minimum in MIN_FREE_GB.items():
        try:
            free = shutil.disk_usage(place).free // 2**30
        except OSError:
            out.append(result("disk:" + place, UNKNOWN, "cannot read " + place))
            continue
        out.append(result("disk:" + place, OK if free >= minimum else BROKEN, "%d GB free on %s (at least %d)" % (free, place, minimum)))
    return out


def check_gpu():
    tool = shutil.which("nvidia-smi") or "/usr/lib/wsl/lib/nvidia-smi"
    code, out, _ = run([tool, "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"], 15)
    parts = out.strip().split(",")
    if code or len(parts) != 3:
        return [result("gpu", BROKEN, "the graphics card does not answer (nvidia-smi exit %d)" % code, None, "restart Windows, or update the NVIDIA driver")]
    return [result("gpu", OK, "%s%% busy, %.1f of %.1f GB used" % (parts[0].strip(), int(parts[1]) / 1024, int(parts[2]) / 1024))]


def remote_control_repos():
    code, out, _ = run(["systemctl", "--user", "list-units", "--all", "--plain", "--no-legend", "claude-remote-control@*.service"])
    return sorted(set(re.findall(r"claude-remote-control@([\w.-]+)\.service", out))) if code == 0 else []


def judge_remote_control(repo, doc, now):
    key, owner = "remote-control:" + repo, None
    if not doc or "running" not in doc:
        return result(key, UNKNOWN, "Remote Control: the status script gave no answer")
    if not doc.get("installed"):
        return result(key, NOT_CONFIGURED, "Remote Control is not installed for " + repo)
    if doc.get("api_key_in_env"):
        return result(key, BROKEN, "Remote Control runs with an API key, not with the plan login", None, "remove the key from the unit's environment")
    if not doc.get("logged_in"):
        return result(key, BROKEN, "the Claude login has ended, so Remote Control cannot work", None, "claude auth login")
    if not doc.get("running"):
        return result(key, BROKEN, "Remote Control for %s does not run: %s" % (repo, doc.get("error") or "no Ready line"), "restart-unit claude-remote-control@%s.service" % repo)
    ends = parse_time(doc.get("login_expires_at"))
    if ends and ends - now < LOGIN_WARN_DAYS * DAY:
        return result(key, BROKEN, "the Claude login ends in %s; then the phone cannot connect" % age_text(ends - now), None, "claude auth login")
    return result(key, OK, "Remote Control for %s is serving%s" % (repo, ", login ends in " + age_text(ends - now) if ends else ""))


def check_remote_control(now):
    repos = remote_control_repos()
    if not repos:
        return [result("remote-control", NOT_CONFIGURED, "no Remote Control service is installed")]
    out = []
    for repo in repos:
        _, text, _ = run(["bash", os.path.join(common.ROOT, "scripts", "remote-control-status.sh"), repo], 60)
        try:
            doc = json.loads(text)
        except ValueError:
            doc = None
        out.append(judge_remote_control(repo, doc, now))
    return out


def check_units():
    out = []
    for unit, fix in (("hermes-control.service", "restart-unit hermes-control.service"), ("tailscaled.service", None), ("ollama-forward.socket", None),
                      (CANARY_UNIT, "restart-unit " + CANARY_UNIT)):
        code, text, _ = run(["systemctl", "--user", "show", unit, "-p", "LoadState", "-p", "ActiveState"])
        props = dict(l.split("=", 1) for l in text.splitlines() if "=" in l)
        key = "unit:" + unit
        if code or not props:
            out.append(result(key, UNKNOWN, "systemd does not answer"))
        elif props.get("LoadState") != "loaded":
            if unit != CANARY_UNIT:
                out.append(result(key, NOT_CONFIGURED, unit + " is not installed"))
        elif props.get("ActiveState") in ("active", "activating", "reloading"):
            out.append(result(key, OK, unit + " runs"))
        else:
            out.append(result(key, BROKEN, "%s is %s" % (unit, props.get("ActiveState")), fix, None if fix else "systemctl --user restart " + unit))
    return out


def env_file(name):
    values = {}
    try:
        with open(os.path.join(CONF, name), encoding="utf-8") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                values[k] = v.strip("\"'")
    except OSError:
        pass
    return values


def check_telegram():
    conf = env_file("telegram.env")
    token, chat = conf.get("TELEGRAM_BOT_TOKEN"), conf.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return [result("telegram", NOT_CONFIGURED, "no Telegram bot yet, so alerts only go to a log file", None, "bash scripts/setup-telegram.sh")]
    api = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org")
    # getChat proves the token and the chat without sending a message. The token goes in on stdin, never as an argument.
    code, out, _ = run(["curl", "-sS", "-K", "-", "--max-time", "15", "--retry", "1"], 40, 'url = "%s/bot%s/getChat"\ndata = "chat_id=%s"\n' % (api, token, chat))
    if code == 0 and re.match(r'\{"ok": ?true', out):
        last = ""
        try:
            with open(common.path("notify.log"), encoding="utf-8") as f:
                last = f.readlines()[-1]
        except (OSError, IndexError):
            pass
        if " FAILED(" in last:
            return [result("telegram", BROKEN, "Telegram answers, but the last message was not delivered", None, "tail ~/.local/state/dsm-shai/notify.log")]
        return [result("telegram", OK, "Telegram accepts the bot and the chat")]
    return [result("telegram", BROKEN, "Telegram refuses the bot or the chat" if code == 0 else "Telegram cannot be reached", None, "bash scripts/setup-telegram.sh")]


def check_heartbeat(now):
    if not env_file("heartbeat.env").get("HEARTBEAT_URL"):
        return [result("heartbeat", NOT_CONFIGURED, "no outside monitor yet, so nobody notices when this PC is off", None, "bash scripts/setup-heartbeat.sh")]
    last = read_time("heartbeat-last-success")
    if last is None or now - last > HEARTBEAT_MAX_AGE:
        return [result("heartbeat", BROKEN, "the last accepted heartbeat was %s" % (age_text(now - last) + " ago" if last else "never"), None, "systemctl --user status dsm-shai-heartbeat")]
    return [result("heartbeat", OK, "the outside monitor hears this PC")]


def judge_age(key, label, last, limit, now, owner):
    if last is None:
        return result(key, BROKEN, label + " has never succeeded", None, owner)
    status = OK if now - last <= limit else BROKEN
    return result(key, status, "%s: %s ago" % (label, age_text(now - last)), None, owner if status == BROKEN else None)


def check_backups(now, offsite_configured=None):
    if offsite_configured is None:
        offsite_configured = os.path.exists(os.path.expanduser("~/.config/restic/spaces.env"))
    look = "journalctl --user -u dsm-shai-backup -n 50"
    out = [judge_age("backup-local", "local backup", read_time("last-success"), BACKUP_MAX_AGE, now, look)]
    if not offsite_configured:
        return out + [result("backup-offsite", NOT_CONFIGURED, "no off-PC backup: one dead disk loses everything"),
                      result("restore-drill", NOT_CONFIGURED, "no off-PC backup to restore from")]
    out.append(judge_age("backup-offsite", "off-PC backup", read_time("offsite-last-success"), BACKUP_MAX_AGE, now, look))
    drill = judge_age("restore-drill", "restore drill", read_time("restore-drill-last-success"), DRILL_MAX_AGE, now, "bash scripts/restore-drill.sh")
    for name, item in (("offsite-last-result", out[-1]), ("restore-drill-last-result", drill)):
        try:
            with open(common.path(name), encoding="utf-8") as f:
                if f.read().startswith("failed"):
                    item.update(status=BROKEN, detail=item["detail"] + "; the last run FAILED")
        except OSError:
            pass
    return out + [drill]


def check_scheduled(now):
    """The audits, the full test and the drill (job.py): one that failed, one that did not run and one that never ended are all faults."""
    import job
    code, text, _ = run(["systemctl", "--user", "list-unit-files", "dsm-shai-job@*.timer", "--no-legend", "--plain"])
    if code not in (0, 1):
        return [result("scheduled-jobs", UNKNOWN, "systemd does not answer")]
    on = {l.split("@", 1)[1].split(".timer")[0] for l in text.splitlines() if "@" in l and l.split()[1:2] == ["enabled"]}
    runs, out = job.last_runs(now - 70 * DAY), []
    seen = {n: t for n, t in common.read_json("jobs-seen.json", {}).items() if n in on}     # when a timer was first seen: it gets one period to run
    fresh = dict(seen, **{n: int(now) for n in on if n not in seen})
    if fresh != common.read_json("jobs-seen.json", {}):
        common.write_json("jobs-seen.json", fresh)
    paused = common.read_json("paused.json", None)
    for name, (_, _, oldest, longest, _) in job.JOBS.items():
        key, look = "scheduled:" + name, "journalctl --user -u dsm-shai-job@%s -n 50" % name
        start, end = runs.get(name, (None, None))
        last = start["at"] if start else fresh.get(name, now)
        if name not in on:
            continue
        if start and not end and now - last > longest:
            out.append(result(key, BROKEN, "the job %s started %s ago and never finished" % (name, age_text(now - last)), None, look))
        elif now - last > oldest and not paused:
            out.append(result(key, BROKEN, "the job %s has not run for %s" % (name, age_text(now - last)), None, look))
        elif end and not end["ok"]:
            out.append(result(key, BROKEN, "the job %s: %s" % (name, end["text"][:700]), None, look))
    missing = sorted(set(job.JOBS) - on)
    if missing:
        out.append(result("scheduled-jobs", NOT_CONFIGURED, "no timer installed for: " + ", ".join(missing)))
    waiting = sorted(n for n in on if n in job.JOBS and n not in runs)
    return out or [result("scheduled-jobs", OK, "%d jobs on time%s" % (len(on), "; not run yet: " + ", ".join(waiting) if waiting else ""))]


def check_pause():
    p = common.read_json("paused.json", None)
    return [result("autonomous-work", OFF, "paused since %s" % time.strftime("%b %d %H:%M", time.localtime(p.get("at", 0))), None, "bash scripts/pause-all.sh --resume")] if p else []


# ---- everything ----------------------------------------------------------------------------------------------------------------------
def guarded(name, check, *args):
    try:
        return check(*args)
    except Exception as e:                               # one broken check must not hide the others
        return [result(name, UNKNOWN, "%s: the check failed (%s)" % (name, type(e).__name__))]


def run_all(now=None):
    now = now or time.time()
    out = []
    code, _, err = run(["kubectl", "--request-timeout=10s", "get", "--raw", "/readyz"], 20)
    if code:
        out.append(result("cluster", BROKEN, "the cluster does not answer: %s" % (err.strip().splitlines() or ["?"])[-1][:120], None, "sudo systemctl restart k3s (or make start)"))
    else:
        out.append(result("cluster", OK, "the API answers"))
        items = (kube("get", "pods,deployments,statefulsets,daemonsets,jobs,cronjobs", "-A", timeout=60) or {}).get("items")
        flux = (kube("get", "kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io,gitrepositories.source.toolkit.fluxcd.io", "-A") or {}).get("items")
        out += guarded("pods", check_workloads, items) if items else [result("pods", UNKNOWN, "cannot list the pods")]
        out += guarded("jobs", check_jobs, items, now) if items else []
        out += guarded("flux", check_flux, flux) if flux else [result("flux", UNKNOWN, "cannot list the Flux objects")]
        out += guarded("mesh", check_mesh) + guarded("squid", check_proxy, items) + guarded("calls", check_from_hermes, items or [])
        out += guarded("model", check_model, items or [], now)
    for name, check, args in (("disk", check_disk, ()), ("gpu", check_gpu, ()), ("remote-control", check_remote_control, (now,)), ("units", check_units, ()),
                              ("telegram", check_telegram, ()), ("heartbeat", check_heartbeat, (now,)), ("backups", check_backups, (now,)),
                              ("scheduled-jobs", check_scheduled, (now,)), ("pause", check_pause, ())):
        out += guarded(name, check, *args)
    return out


if __name__ == "__main__":
    import sys
    sys.exit("run watchdog.py")
