"""Loads envhealth.py by path and builds cluster data for the offline unit tests (standard library only)."""
import importlib.util, os

JOBDIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.path.join(JOBDIR, "..", "..", "..", ".."))
_spec = importlib.util.spec_from_file_location("envhealth", os.path.join(JOBDIR, "envhealth.py"))
envhealth = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(envhealth)
NOW = 1_800_000_000


def pod(name, phase="Running", owner=("ReplicaSet", "rs"), waiting=None, message="", image="", started="2026-12-01T00:00:00Z", ready=True):
    ok = ready and not waiting and phase == "Running"
    cs = {"image": image, "restartCount": 0, "state": {"waiting": {"reason": waiting, "message": message}} if waiting else {"running": {}}}
    return {"metadata": {"name": name, "ownerReferences": [{"kind": owner[0], "name": owner[1]}] if owner else []},
            "status": {"phase": phase, "startTime": started, "containerStatuses": [cs],
                       "conditions": [{"type": "Ready", "status": "True" if ok else "False"}]}}


def ztunnel(restarts):
    p = pod("ztunnel-1", owner=("DaemonSet", "ztunnel"))
    p["metadata"]["labels"] = {"app": "ztunnel"}
    p["status"]["containerStatuses"] = [{"restartCount": restarts, "state": {"running": {"startedAt": "2026-12-22T14:23:47Z"}}}]
    return p


ZTUNNEL_RESTARTED, ZTUNNEL_FRESH = ztunnel(3), ztunnel(0)


def job(name, cron, succeeded=0, failed=0, created="2026-12-09T00:00:00Z"):
    return {"metadata": {"name": name, "creationTimestamp": created, "ownerReferences": [{"kind": "CronJob", "name": cron}]},
            "status": {"succeeded": succeeded, "failed": failed}}


def cond(name, message, status="False"):
    return {"metadata": {"name": name}, "status": {"conditions": [{"type": "Ready", "status": status, "message": message}]}}


def raw(**kw):
    base = {"now": NOW, "flux": [cond("istio", "ok", "True")], "hermes_pods": [pod("hermes-1")],
            "http": {"realm": 200, "litellm": 200, "openviking": 200}, "squid": "HTTP/1.1 200 Connection established",
            "maintainer_entries": [{"event": "run", "status": "ok", "ts": NOW - 600}], "swarm_entries": []}
    for k in ("pods", "jobs", "cronjobs"):
        base[k] = {ns: [] for ns in envhealth.NAMESPACES}
        base[k].update(kw.pop(k, {}))
    base.update(kw)
    return base


def resolve(r):
    return envhealth.find_causes(envhealth.find_problems(r)[0], r)
