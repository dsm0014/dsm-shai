"""The monthly fire drill (spec 27): break two harmless parts, and check that the watchdog finds them, repairs them and sends the message.

The parts are canaries that do nothing: the user service dsm-shai-canary on this PC, and the deployment canary in the namespace ops, which
reports "not ready" while /tmp/broken exists. Nothing real is stopped. The real watchdog on its real timer does the work; the drill only breaks
things, waits and reads the records. The four faults of the gate (Hermes, model, proxy, Remote Control) also run against made-up results here."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks
import common
from common import ROOT, read_json, read_jsonl, run

LIMIT = 35 * 60                                          # two passes to confirm, one to repair, one to see that it worked; twice if a pass is busy
HOST, CLUSTER = checks.CANARIES


def working():
    """The canaries that exist and are healthy, as {fault key: how to break it}."""
    ready = {}
    if run(["systemctl", "--user", "is-active", checks.CANARY_UNIT])[0] == 0:
        ready[HOST] = ["systemctl", "--user", "kill", "--signal=KILL", checks.CANARY_UNIT]
    items = (checks.kube("-n", "ops", "get", "pods") or {}).get("items")
    pod = checks.live_pod(items, "ops", "canary")
    if pod:
        ready[CLUSTER] = ["kubectl", "-n", "ops", "exec", pod, "--", "touch", "/tmp/broken"]
    return ready


def judge(broken, since):
    """{fault key: what is still missing}; empty when every part was repaired and its message went out."""
    repaired = {r["fault"] for r in read_jsonl("heal.jsonl", since) if r.get("outcome") == "done"}
    told = {k: r["outcome"] for r in read_jsonl("messages.jsonl", since) if r.get("level") == "info" for k in r["faults"]}
    return {k: "no repair" if k not in repaired else "repaired, but not seen working again" if k not in told else "the message was not delivered"
            for k in broken if k not in repaired or told.get(k, "failed") == "failed"}, told


def rehearsal():
    """The decisions for the four faults of the gate, on made-up results."""
    code, _, err = run([sys.executable, "-I", "-m", "unittest", "discover", "-s", os.path.join(ROOT, "scripts", "tests"), "-p", "test_healing_watchdog.py"], 120)
    return code == 0, err.strip().splitlines()[-1:] or ["no output"]


def fire_drill(limit=LIMIT, pause=20):
    last = read_json("watchdog.json", {}).get("at", 0)
    if time.time() - last > 15 * 60:
        return False, "Fire drill: the watchdog has not run for 15 minutes, so nothing was broken on purpose"
    parts = working()
    missing = [k for k in checks.CANARIES if k not in parts]
    if missing:
        return False, "Fire drill: not run, because this canary is missing or already broken: " + ", ".join(missing)
    fine, why = rehearsal()
    began = int(time.time())                             # the records carry whole seconds
    for key, command in parts.items():
        if run(command, 40)[0]:
            return False, "Fire drill: %s could not be broken on purpose" % key
    left, told = judge(parts, began)
    while left and time.time() - began < limit:
        time.sleep(pause)
        left, told = judge(parts, began)
    if left:
        return False, "Fire drill FAILED after %d min: %s" % ((time.time() - began) // 60, "; ".join("%s: %s" % i for i in left.items()))
    text = "Fire drill: both canaries were found broken and repaired in %d min." % ((time.time() - began) // 60)
    text += " The message arrived at Telegram." if set(told[k] for k in parts) == {"sent"} else " NOT proven: the message, because Telegram is not configured."
    return fine, text + " Rehearsal of the four real faults on made-up results: %s." % ("passed" if fine else "FAILED (%s)" % why[0])
