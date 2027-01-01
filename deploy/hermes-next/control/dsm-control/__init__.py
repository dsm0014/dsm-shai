"""dsm-control: the emergency commands of spec 26, as a Hermes plugin. No model is involved.

Typed in Telegram:   /status   /fix   /gpu off   /gpu on   /pause   /undo

The pod has no rights on the host or the cluster. This plugin can only put one of six fixed words in a folder; a runner on the host
(scripts/hermes-control-runner.py) picks it up over a connection that the host opened, checks it again, and runs its own script.

/status, /pause and /undo are also built-in Hermes commands, and a plugin may not take a built-in name. So a message that starts with one
of them is renamed on arrival (/status -> /dsm-status), before Hermes looks at it. Hermes still checks who sent it after that. The
built-in versions stay reachable with an argument: /pause off (lift Hermes's own pause), /undo 1, /status full.
"""
import os
import re
import time
import uuid

CONTROL_DIR = os.environ.get("DSM_CONTROL_DIR", "/run/dsm-control")
WAIT_SECONDS = 28            # the host answers within 20 s, with "still working" if the action takes longer
RUNNER_FRESH_SECONDS = 10    # the relay touches runner-alive every second while the host is connected
WORDS = frozenset({"status", "fix", "gpu-off", "gpu-on", "pause", "undo"})
RENAMED = {"status": "dsm-status", "pause": "dsm-pause", "undo": "dsm-undo"}
COMMAND_RE = re.compile(r"^/(status|pause|undo)(?:@\w+)?\s*$", re.IGNORECASE)


def rename_builtin(text):
    """'/status' -> '/dsm-status'; anything else, arguments included -> None (leave the message alone)."""
    match = COMMAND_RE.match(text or "")
    return "/" + RENAMED[match.group(1).lower()] if match else None


def on_message(event=None, **_):
    renamed = rename_builtin(getattr(event, "text", None))
    return {"action": "rewrite", "text": renamed} if renamed else None


def runner_connected(now=None):
    try:
        return (now or time.time()) - os.stat(os.path.join(CONTROL_DIR, "runner-alive")).st_mtime < RUNNER_FRESH_SECONDS
    except OSError:
        return False


def ask_host(word, wait=WAIT_SECONDS):
    """Leave one fixed word for the host and return its answer."""
    if word not in WORDS:
        return "Unknown request."
    if not runner_connected():
        return ("The command runner on the PC is not connected, so nothing was done. From a Claude session run: "
                "systemctl --user status hermes-control")
    request_id = uuid.uuid4().hex
    requests, answers = os.path.join(CONTROL_DIR, "requests"), os.path.join(CONTROL_DIR, "answers")
    os.makedirs(requests, exist_ok=True)
    os.makedirs(answers, exist_ok=True)
    answer = os.path.join(answers, request_id)
    with open(os.path.join(requests, request_id + ".tmp"), "w", encoding="ascii") as f:
        f.write(word)
    os.replace(os.path.join(requests, request_id + ".tmp"), os.path.join(requests, request_id))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            with open(answer, encoding="utf-8") as f:
                text = f.read()
            os.remove(answer)
            return text.strip() or "Done (no output)."
        except FileNotFoundError:
            time.sleep(0.2)
    try:
        os.remove(os.path.join(requests, request_id))  # not picked up: make sure it does not run later
        return "The PC did not pick the request up, and it was withdrawn. Nothing was done."
    except FileNotFoundError:
        return "The PC took the request but did not answer in %d seconds. Check /status." % wait


def gpu(raw_args):
    word = {"off": "gpu-off", "on": "gpu-on"}.get((raw_args or "").strip().lower())
    return ask_host(word) if word else "Usage: /gpu off (free the card for games) or /gpu on"


def register(ctx):
    ctx.register_hook("pre_gateway_dispatch", on_message)
    # busy_policy="dispatch": answer while a task is running, not after it.
    for name, handler, text in (
        ("dsm-status", lambda raw_args: ask_host("status"), "Health, queue and model in use"),
        ("fix", lambda raw_args: ask_host("fix"), "Run the repair steps now"),
        ("gpu", gpu, "off: free the card for games; on: give it back"),
        ("dsm-pause", lambda raw_args: ask_host("pause"), "Stop all autonomous work"),
        ("dsm-undo", lambda raw_args: ask_host("undo"), "Open a pull request that reverts the last applied change"),
    ):
        ctx.register_command(name, handler, description=text, args_hint="<off|on>" if name == "gpu" else "", busy_policy="dispatch")
