"""The approved repairs of spec 27, and nothing else: restart a service, unload the model, re-sync Flux. "Clear a stuck job" means deleting
the Job, so it is never done here: the watchdog reports the exact command for the owner. No repair deletes, scales, suspends, or touches
data, secrets, permissions or network rules.

A repair is named by a fixed string made in checks.py. perform() takes it apart again and refuses everything that is not on a list."""
import json
import os
import re
import time

import checks
import common
from common import HOUR, run

ATTEMPTS, WINDOW = 2, 6 * HOUR                           # automatic attempts per fault
OWNER_ATTEMPTS = 4                                       # with /fix, automatic ones included
SETTLE = 9 * 60                                          # a repair gets this long to work before the next one
HOLD_MAX_AGE = 12 * HOUR
UNIT_RE = re.compile(r"^(claude-remote-control@[\w.-]+|hermes-control|dsm-shai-canary)\.service$")
FLUX_RE = re.compile(r"^(kustomization|helmrelease|source-git) ([a-z0-9-]+) ([a-z0-9.-]+)$")


def describe(fix):
    what, _, rest = fix.partition(" ")
    return {"restart": "restart " + rest, "restart-unit": "restart " + rest, "unload-model": "unload the model",
            "flux": "re-sync Flux: " + rest}.get(what, fix)


def perform(fix, attempt=1):
    """(worked, text). attempt is 1 for the first try of this fault; the model is unloaded first and its server restarted second."""
    what, _, rest = fix.partition(" ")
    if what == "unload-model" and not rest:
        return restart("ollama/ollama") if attempt > 1 else unload()
    if what == "restart":
        return restart(rest)
    if what == "restart-unit" and UNIT_RE.match(rest):
        code, _, err = run(["systemctl", "--user", "restart", rest], 90)
        return code == 0, "restarted " + rest if code == 0 else "could not restart %s: %s" % (rest, err.strip()[-150:])
    m = FLUX_RE.match(rest) if what == "flux" else None
    if m:
        kind, ns, name = m.groups()
        command = ["flux", "reconcile", *kind.split("-"), name, "-n", ns, "--timeout", "90s"] + (["--with-source"] if kind == "kustomization" else [])
        code, _, err = run(command, 120)
        return code == 0, "re-synced %s %s" % (kind, name) if code == 0 else "Flux could not re-sync %s: %s" % (name, err.strip()[-150:])
    return False, "refused: %r is not an approved repair" % fix[:60]


def restart(full):
    if full not in checks.RESTARTABLE:
        return False, "refused: %r is not on the restart list" % full[:60]
    ns, name = full.split("/")
    # With kubectl's own field manager, Flux takes the restart annotation out again at its next pass, which is a second restart.
    code, _, err = run(["kubectl", "-n", ns, "rollout", "restart", "deploy/" + name, "--field-manager=flux-client-side-apply"], 40)
    return code == 0, "restarted " + full if code == 0 else "could not restart %s: %s" % (full, err.strip()[-150:])


def unload():
    """Ask Ollama to drop every loaded model. A generation that hangs can survive this; then the second attempt restarts the server."""
    base = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    code, out, _ = run(["curl", "-sS", "-m", "15", base + "/api/ps"], 20)
    try:
        names = [m["name"] for m in json.loads(out)["models"]] if code == 0 else None
    except (ValueError, KeyError, TypeError):
        names = None
    if names is None:
        return False, "the model server does not answer"
    for name in names:
        run(["curl", "-sS", "-m", "30", base + "/api/generate", "-d", json.dumps({"model": name, "keep_alive": 0})], 35)
    return True, "asked to unload %s" % ", ".join(names) if names else "no model was loaded"


def hold(items=None, now=None):
    """(kind, reason) why nothing may be restarted now, or (None, ""). kind "backup": services are down on purpose, so do not count them."""
    now = now or time.time()
    code, out, _ = run(["systemctl", "--user", "show", "dsm-shai-backup.service", "-p", "ActiveState", "-p", "ExecMainStartTimestamp", "--timestamp=unix"])
    if code == 0 and re.search(r"ActiveState=(activating|active|deactivating)", out):
        return "backup", "the nightly backup is running"
    if run(["pgrep", "-f", r"scripts/(backup|offsite|restore-drill)\.sh"])[0] == 0:
        return "backup", "a backup or restore drill is running"
    code, out, _ = run(["systemctl", "--user", "show", "dsm-shai-backup.timer", "-p", "NextElapseUSecRealtime", "--timestamp=unix"])
    m = re.search(r"=@(\d+)", out)
    if m and 0 < int(m.group(1)) - now < 600:
        return "soon", "the nightly backup starts in a few minutes"
    folder = common.path("holds")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        full = os.path.join(folder, name)
        if now - os.path.getmtime(full) < HOLD_MAX_AGE:
            with open(full, encoding="utf-8", errors="replace") as f:
                return "hold", ("%s: %s" % (name, f.readline().strip()))[:120]
    code, out, _ = run(["pgrep", "-a", "llama-server|llama-bench|llama-cli"])
    if code == 0 and any("/.ollama/models/" not in line for line in out.splitlines()):
        return "hold", "a model trial is running (a llama.cpp process that is not Ollama's)"
    # Docker Desktop's containers run beside WSL, so their processes are not in the list above.
    code, out, _ = run(["docker", "ps", "--format", "{{.Names}} {{.Image}}"], 15)
    if code == 0 and re.search(r"model-trial|llama\.cpp", out):
        return "hold", "a model trial is running (a llama.cpp container)"
    try:
        with open("/proc/uptime", encoding="ascii") as f:
            if float(f.read().split()[0]) < 900:
                return "soon", "the PC started less than 15 minutes ago"
    except (OSError, ValueError):
        pass
    return None, ""
