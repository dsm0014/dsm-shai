#!/usr/bin/env python3
"""Who can really call what in the cluster (spec 28 step 5). Real pods try every connection in the table, the forbidden ones included, and any
difference from CALLERS is a failure. It sends one harmless request per connection ("GET /", or a TLS question to Postgres) and prints no reply.

  network-matrix.py           exit 0 when everything matches, 1 on a difference, 2 when a source pod could not be asked
  network-matrix.py --table   also print every result

"Open" means that bytes came back: a connection that the mesh accepts and then resets counts as refused. Takes about 20 seconds.
"""
import concurrent.futures as cf
import json
import subprocess
import sys

# target: (host, port, who may call it)
CALLERS = {
    "chat": ("chat.llamacpp.svc", 8080, {"openviking", "hermes", "hermes-next", "hermes-tasks", "gpu-exporter"}),
    "embed": ("embed.llamacpp.svc", 8080, {"openviking", "gpu-exporter"}),
    "litellm": ("litellm.litellm.svc", 4000, set()),
    "postgres": ("postgres.litellm.svc", 5432, {"litellm"}),
    "openviking": ("openviking.openviking.svc", 1933, {"hermes", "hermes-next", "claude-gate", "litellm"}),   # litellm: its MCP gateway; goes with it
    "claude-gate": ("claude-gate.openviking.svc", 8080, set()),
    "hermes-api": ("hermes-api.hermes.svc", 8642, {"litellm"}),
    "hermes-metrics": ("hermes-metrics.hermes.svc", 9101, set()),
    "realm": ("realm.hermes.svc", 8080, set()),
    "squid-restricted": ("squid.egress-proxy.svc", 3128, {"hermes"}),
    "squid-research": ("squid.egress-proxy.svc", 3129, {"hermes"}),
    "squid-next": ("squid.egress-proxy.svc", 3130, {"hermes-next", "hermes-tasks"}),
    "prometheus": ("kube-prometheus-stack-prometheus.monitoring.svc", 9090, {"realm"}),
    "alertmanager": ("kube-prometheus-stack-alertmanager.monitoring.svc", 9093, set()),
    "grafana": ("kube-prometheus-stack-grafana.monitoring.svc", 80, set()),
    "gpu-exporter": ("gpu-exporter.monitoring.svc", 9400, set()),
}
# source: (namespace, deployment, container, python). Prometheus and Grafana have no Python: their own health checks cover them.
SOURCES = {
    "hermes": ("hermes", "hermes", "hermes", "python3"),
    "hermes-next": ("hermes", "hermes-next", None, "python3"),
    "hermes-tasks": ("hermes", "hermes-tasks", None, "python3"),
    "realm": ("hermes", "realm", None, "python3"),
    "openviking": ("openviking", "openviking", None, "python3"),
    "claude-gate": ("openviking", "claude-gate", None, "python3"),
    "litellm": ("litellm", "litellm", None, "python3"),
    "gpu-exporter": ("monitoring", "gpu-exporter", None, "python3"),
}
PROBE = r"""
import concurrent.futures as cf, json, socket
def probe(t):
    name, host, port = t
    try:
        with socket.create_connection((host, port), timeout=6) as s:
            s.settimeout(6)
            s.sendall(b"\x00\x00\x00\x08\x04\xd2\x16\x2f" if port == 5432 else b"GET / HTTP/1.0\r\nHost: " + host.encode() + b"\r\n\r\n")
            return name, "open" if s.recv(1) else "closed"
    except socket.gaierror: return name, "no such name"
    except Exception as e: return name, type(e).__name__
with cf.ThreadPoolExecutor(20) as pool: print(json.dumps(dict(pool.map(probe, TARGETS))))
"""


def ask(source):
    ns, deploy, container, python = SOURCES[source]
    targets = [(n, h, p) for n, (h, p, _) in CALLERS.items() if n.split("-")[0] != source or source == "hermes" and n.startswith("hermes")]
    cmd = ["kubectl", "-n", ns, "exec", "-i", "deploy/" + deploy] + (["-c", container] if container else []) + ["--", python, "-I", "-"]
    try:
        r = subprocess.run(cmd, input="TARGETS = %r\n%s" % (targets, PROBE), capture_output=True, text=True, timeout=60)
        return source, json.loads(r.stdout.strip().splitlines()[-1]), ""
    except (ValueError, IndexError):
        return source, None, r.stderr.strip()[-200:]
    except subprocess.TimeoutExpired:
        return source, None, "no answer in 60 s"


def differences(source, got):
    """A pod may always call itself, so that is not judged."""
    own = {"hermes": ("hermes-api", "hermes-metrics")}.get(source, (source,))
    out = []
    for name, state in got.items():
        want = source in CALLERS[name][2]
        if name in own:
            continue
        if state == "no such name":
            out.append("%s -> %s: the service does not exist" % (source, name))
        elif (state == "open") != want:
            out.append("%s -> %s: %s, but it must be %s" % (source, name, state, "open" if want else "refused"))
    return out


def main():
    bad, silent, tried = [], [], 0
    with cf.ThreadPoolExecutor(len(SOURCES)) as pool:
        for source, got, why in pool.map(ask, SOURCES):
            if got is None:
                silent.append("%s could not be asked: %s" % (source, why))
                continue
            tried += len(got)
            bad += differences(source, got)
            if "--table" in sys.argv:
                print("%-13s open: %s" % (source, ", ".join(n for n, s in got.items() if s == "open") or "nothing"))
    print("\n".join(bad + silent + ["%d connections tried from %d pods: %d differences" % (tried, len(SOURCES) - len(silent), len(bad))]))
    return 1 if bad else 2 if silent else 0


if __name__ == "__main__":
    sys.exit(main())
