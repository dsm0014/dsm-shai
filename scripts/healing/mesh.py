"""Which ambient pods are really enrolled in the mesh. Asks ztunnel itself: its config dump lists every pod that it runs a proxy for
(workloadState, state "Up"). The older test searched ztunnel's log for "pod received", but that log rotates, so after some days it
called healthy pods unenrolled (spec 27).

Usage: mesh.py        prints one "NOT ENROLLED: ns/pod ..." line per gap, then "done (N enrolled, M not)".
Exit 0 = checked, 2 = cannot check, 3 = this cluster has no ztunnel. Changes nothing.
"""
import contextlib
import json
import os
import re
import select
import subprocess
import sys
import time
import urllib.request

KUBECTL = os.environ.get("KUBECTL", "kubectl").split()
SETTLE_SECONDS = 120                                    # a new pod is enrolled within seconds


class CannotCheck(Exception):
    pass


def enrolled_uids(dump):
    """Pod UIDs that this ztunnel has a working proxy for."""
    state = dump.get("workloadState")
    if not isinstance(state, dict):
        raise CannotCheck("ztunnel's config dump has no workloadState (did its format change?)")
    return {uid for uid, w in state.items() if (w or {}).get("state") == "Up"}


def should_be_enrolled(pod, ambient_namespaces, now):
    meta, spec, status = pod["metadata"], pod.get("spec") or {}, pod.get("status") or {}
    mode = (meta.get("labels") or {}).get("istio.io/dataplane-mode")
    if status.get("phase") != "Running" or spec.get("hostNetwork") or mode == "none":
        return False
    if mode != "ambient" and meta["namespace"] not in ambient_namespaces:
        return False
    started = status.get("startTime")
    return bool(started) and now - parse_time(started) > SETTLE_SECONDS


def parse_time(text):
    import calendar
    return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))


def gaps(pods, ambient_namespaces, dumps, now):
    """Pods that should be enrolled and are not. dumps: node name -> config dump of the ztunnel there."""
    out = []
    uids = {node: enrolled_uids(d) for node, d in dumps.items()}
    for p in pods:
        if should_be_enrolled(p, ambient_namespaces, now) and p["metadata"]["uid"] not in uids.get(p["spec"].get("nodeName"), set()):
            out.append(p)
    return out


def kube_json(*args):
    done = subprocess.run(KUBECTL + list(args) + ["-o", "json"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise CannotCheck("kubectl: %s" % (done.stderr.strip().splitlines() or ["failed"])[-1][:200])
    return json.loads(done.stdout)


@contextlib.contextmanager
def admin_port(pod):
    """ztunnel's admin page listens on its own loopback only, so open a port-forward for a moment."""
    p = subprocess.Popen(KUBECTL + ["-n", "istio-system", "port-forward", "--address", "127.0.0.1", "pod/" + pod, ":15000"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        ready = select.select([p.stdout], [], [], 15)[0]
        m = re.search(r"127\.0\.0\.1:(\d+)", p.stdout.readline() if ready else "")
        if not m:
            raise CannotCheck("no port-forward to " + pod)
        yield "http://127.0.0.1:" + m.group(1)
    finally:
        p.terminate()
        p.wait(timeout=10)


def config_dump(pod):
    with admin_port(pod) as base:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(base + "/config_dump", timeout=15) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            raise CannotCheck("no config dump from %s (%s)" % (pod, type(e).__name__))


def live_gaps():
    """(pods that are not enrolled, number checked), or None when the cluster has no ztunnel."""
    pods = kube_json("get", "pods", "-A")["items"]
    zt = [p for p in pods if p["metadata"]["namespace"] == "istio-system" and (p["metadata"].get("labels") or {}).get("app") == "ztunnel"]
    if not zt:
        return None
    namespaces = {n["metadata"]["name"] for n in kube_json("get", "ns", "-l", "istio.io/dataplane-mode=ambient")["items"]}
    dumps = {p["spec"]["nodeName"]: config_dump(p["metadata"]["name"]) for p in zt if p["status"].get("phase") == "Running"}
    now = time.time()
    # Read again: a pod that was replaced in the meantime is not a gap.
    alive = {p["metadata"]["uid"] for p in kube_json("get", "pods", "-A")["items"]}
    missing = [p for p in gaps(pods, namespaces, dumps, now) if p["metadata"]["uid"] in alive]
    return missing, sum(should_be_enrolled(p, namespaces, now) for p in pods)


def main():
    try:
        found = live_gaps()
    except (CannotCheck, OSError, ValueError, subprocess.SubprocessError) as e:
        print("cannot check: %s" % e)
        return 2
    if found is None:
        print("no ztunnel pods found in istio-system")
        return 3
    missing, total = found
    for p in missing:
        owner = ((p["metadata"].get("ownerReferences") or [{}])[0]).get("kind", "none")
        print("NOT ENROLLED: %s/%s (node %s, started %s, controller %s)"
              % (p["metadata"]["namespace"], p["metadata"]["name"], p["spec"].get("nodeName"), p["status"].get("startTime"), owner))
    print("done (%d enrolled, %d not)" % (total - len(missing), len(missing)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
