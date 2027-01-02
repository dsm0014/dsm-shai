"""Cluster objects and a fake `run` for the healing tests (spec 27). The object builders come from the tests of env-health, which the watchdog replaced."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "healing"))
NOW = 1_800_000_000


def pod(name, ns="hermes", phase="Running", owner=("ReplicaSet", None), waiting=None, message="", ready=True, uid=None, **spec):
    ok = ready and not waiting and phase == "Running"
    cs = {"image": "x", "restartCount": 0, "state": {"waiting": {"reason": waiting, "message": message}} if waiting else {"running": {}}}
    refs = [{"kind": owner[0], "name": owner[1] or name.rpartition("-")[0]}] if owner else []
    return {"kind": "Pod", "metadata": {"name": name, "namespace": ns, "uid": uid or "uid-" + name, "ownerReferences": refs, "labels": {}},
            "spec": dict({"nodeName": "n1"}, **spec),
            "status": {"phase": phase, "startTime": "2026-12-01T00:00:00Z", "containerStatuses": [cs],
                       "conditions": [{"type": "Ready", "status": "True" if ok else "False"}]}}


def deployment(name, ns="hermes", want=1, ready=1, progressing="NewReplicaSetAvailable", status="True", kind="Deployment"):
    return {"kind": kind, "metadata": {"name": name, "namespace": ns}, "spec": {"replicas": want},
            "status": {"readyReplicas": ready, "conditions": [{"type": "Progressing", "status": status, "reason": progressing}]}}


def job(name, cron, ns="hermes", succeeded=0, failed=0, active=0, created="2027-01-15T00:00:00Z", start="2027-01-15T00:00:00Z"):
    return {"kind": "Job", "metadata": {"name": name, "namespace": ns, "creationTimestamp": created, "ownerReferences": [{"kind": "CronJob", "name": cron}]},
            "spec": {}, "status": {"succeeded": succeeded, "failed": failed, "active": active, "startTime": start}}


def cronjob(name, ns="hermes", last="2027-01-15T07:59:00Z", suspend=False):      # NOW is 2027-01-15T08:00:00Z
    return {"kind": "CronJob", "metadata": {"name": name, "namespace": ns}, "spec": {"suspend": suspend}, "status": {"lastScheduleTime": last}}


def flux(name, message="ok", status="True", kind="Kustomization", suspend=False):
    return {"kind": kind, "metadata": {"name": name, "namespace": "flux-system"}, "spec": {"suspend": suspend},
            "status": {"conditions": [{"type": "Ready", "status": status, "message": message}]}}


class FakeRun:
    """Answers commands by the first rule whose text is part of the command line, and remembers every command."""

    def __init__(self, *rules):
        self.rules, self.calls = list(rules), []

    def __call__(self, args, timeout=30, stdin=None):
        line = " ".join(args)
        self.calls.append(line)
        for part, answer in self.rules:
            if part in line:
                return answer if isinstance(answer, tuple) else (0, answer, "")
        return 1, "", "no fake for: " + line
