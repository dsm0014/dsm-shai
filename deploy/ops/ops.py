"""Model-slot status and release (spec 22). No LLM is involved, so it answers while both chat slots are busy.

Served to LiteLLM as the model "ops" (Open WebUI: pick "ops", type status, free or help), and run by
`make slot-status` / `make slot-free`. Only an exact command does anything; replies never carry prompt text.

"free" restarts the Hermes deployment (which ends the agent loop, so it cannot retry) and then Ollama (which ends the
generation). A dropped client is not enough: neither stop in Open WebUI nor a Hermes timeout reaches Ollama.
"""
import datetime
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API = "https://kubernetes.default.svc"
SA = "/var/run/secrets/kubernetes.io/serviceaccount"
WINDOW = 900  # seconds of logs that "status" reads

HELP = """Commands (send one word):
- `status`: is the model busy, and what failed in the last 15 minutes
- `free`: stop all model work. Restarts Hermes, then Ollama. Running chats, swarm and nightly jobs are lost; the model reloads on the next message (about a minute).
- `help`: this text"""

HERMES_EVENTS = (
    ("call cut off by Hermes' time limit", re.compile(r"API call stale")),
    ("refused: both slots in use (429)", re.compile(r"API call failed .*RateLimitError")),
    ("gave up after retries", re.compile(r"API call failed after")),
)


class Kube:
    def _request(self, method, path, body=None, ctype=None):
        with open(SA + "/token", encoding="utf-8") as f:
            headers = {"Authorization": "Bearer " + f.read().strip()}
        if ctype:
            headers["Content-Type"] = ctype
        req = urllib.request.Request(API + path, data=body, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context(cafile=SA + "/ca.crt")) as r:
            return r.read().decode("utf-8", "replace")

    def pods(self, ns, app):
        query = urllib.parse.urlencode({"labelSelector": "app.kubernetes.io/name=" + app})
        return json.loads(self._request("GET", "/api/v1/namespaces/%s/pods?%s" % (ns, query)))["items"]

    def logs(self, ns, pod, container=None):
        params = {"sinceSeconds": WINDOW, "tailLines": 5000}
        if container:
            params["container"] = container
        return self._request("GET", "/api/v1/namespaces/%s/pods/%s/log?%s" % (ns, pod, urllib.parse.urlencode(params)))

    def restart(self, ns, name, stamp):
        patch = {"spec": {"template": {"metadata": {"annotations": {"kubectl.kubernetes.io/restartedAt": stamp}}}}}
        self._request("PATCH", "/apis/apps/v1/namespaces/%s/deployments/%s" % (ns, name),
                      json.dumps(patch).encode(), "application/strategic-merge-patch+json")


def serving_pods(kube, ns, app):
    """The deployment's live pods. CronJob pods share the Hermes label, and old Completed pods linger."""
    return [p for p in kube.pods(ns, app)
            if p.get("status", {}).get("phase") in ("Running", "Pending")
            and any(o.get("kind") == "ReplicaSet" for o in p["metadata"].get("ownerReferences", []))]


def model_state(log):
    """What Ollama's chat slot is doing, from its log. Embedding lines share the log but never say these things."""
    busy, tokens, rate = False, 0, 0.0
    for line in log.splitlines():
        if "processing task" in line:
            busy, tokens, rate = True, 0, 0.0
        elif "all slots are idle" in line:
            busy = False
        else:
            m = re.search(r"n_gen =\s*(\d+), tg =\s*([\d.]+)", line)
            if m:
                busy, tokens, rate = True, int(m.group(1)), float(m.group(2))
    if not busy:
        return "idle"
    if not tokens or not rate:
        return "busy: reading the prompt"
    return "busy: %d tokens written so far, about %d s of writing at %.0f tokens/s" % (tokens, tokens / rate, rate)


def status(kube):
    lines, logs = [], {}
    for ns, app, container in (("hermes", "hermes", "hermes"), ("litellm", "litellm", None), ("ollama", "ollama", None)):
        try:
            pods = serving_pods(kube, ns, app)
            if not pods:
                lines.append("- %s: **no pod running**" % app)
                continue
            for p in pods:
                cs = p["status"].get("containerStatuses", [])
                lines.append("- %s: %d/%d ready, %d restarts" % (
                    app, sum(c["ready"] for c in cs), len(cs), sum(c["restartCount"] for c in cs)))
            logs[app] = kube.logs(ns, pods[-1]["metadata"]["name"], container)
        except Exception as e:  # one unreadable part must not hide the rest
            lines.append("- %s: cannot read (%s)" % (app, type(e).__name__))
    state = model_state(logs["ollama"]) if "ollama" in logs else "unknown"
    out = ["**Model:** " + state, "", "**Pods**"] + lines + ["", "**Last 15 minutes**"]
    events = []
    for label, pattern in HERMES_EVENTS:
        hits = [x for x in logs.get("hermes", "").splitlines() if pattern.search(x)]
        if hits:
            when = re.search(r"\d\d:\d\d:\d\d", hits[-1])
            events.append("- Hermes, %s: %d (last at %s UTC)" % (label, len(hits), when.group(0) if when else "?"))
    refused = len(re.findall(r'" 429 ', logs.get("litellm", "")))
    if refused:
        events.append("- LiteLLM refused %d calls (429)" % refused)
    failed = len(re.findall(r"\[GIN\].*\| 5\d\d \|", logs.get("ollama", "")))
    if failed:
        events.append("- Ollama returned %d errors (5xx)" % failed)
    out += events or ["- no timeouts, refusals or errors seen"]
    if state.startswith("busy"):
        out += ["", "Send `free` to stop it."]
    return "\n".join(out)


def free(kube, sleep=time.sleep, now=None):
    stamp = (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()
    old = {p["metadata"]["name"] for p in serving_pods(kube, "hermes", "hermes")}
    kube.restart("hermes", "hermes", stamp)
    # Wait for the old agent to be gone: if Ollama died first, it would retry against the new one.
    for _ in range(45):
        if not old & {p["metadata"]["name"] for p in kube.pods("hermes", "hermes")}:
            break
        sleep(2)
    else:
        return "Hermes is restarting but its old pod is still there after 90 s. Ollama was left alone; send `free` again."
    kube.restart("ollama", "ollama", stamp)
    return ("Freed: Hermes and Ollama are restarting, so all model work has stopped. Give them about a minute, "
            "then resend your message. `status` shows progress.")


def answer(text, kube, lock=threading.Lock()):
    """Reply to one chat message. Open WebUI also sends its title and tag jobs here; those change nothing."""
    if text.lstrip().startswith("### Task:"):
        return json.dumps({"title": "Ops", "tags": [], "follow_ups": [], "queries": []})
    command = text.strip().strip("`.!").lower()
    try:
        if command == "status":
            return status(kube)
        if command == "free":
            if not lock.acquire(blocking=False):
                return "A `free` is already running."
            try:
                return free(kube)
            finally:
                lock.release()
    except Exception as e:
        return "Failed: %s. Try `status`, or `make slot-status` from WSL." % type(e).__name__
    return HELP


def last_user_text(body):
    for message in reversed(body.get("messages") or []):
        if message.get("role") == "user":
            content = message.get("content")
            if isinstance(content, list):
                return "".join(p.get("text", "") for p in content if isinstance(p, dict))
            return content or ""
    return ""


class Handler(BaseHTTPRequestHandler):
    kube = Kube()

    def _send(self, code, ctype, data):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            self._send(200, "text/plain", b"ok")
        elif self.path == "/v1/models":
            self._send(200, "application/json", json.dumps({"object": "list", "data": [{"id": "ops", "object": "model"}]}).encode())
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self._send(404, "text/plain", b"not found")
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 2_000_000:
                raise ValueError("size")
            body = json.loads(self.rfile.read(length))
            text = last_user_text(body)
        except (ValueError, AttributeError, TypeError):
            return self._send(400, "text/plain", b"bad request")
        reply = answer(text, self.kube)
        base = {"id": "ops-%d" % time.time_ns(), "created": int(time.time()), "model": "ops"}
        if not body.get("stream"):
            choice = {"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}
            return self._send(200, "application/json", json.dumps(dict(base, object="chat.completion", choices=[choice])).encode())
        chunks = [{"index": 0, "delta": {"role": "assistant", "content": reply}, "finish_reason": None},
                  {"index": 0, "delta": {}, "finish_reason": "stop"}]
        events = "".join("data: %s\n\n" % json.dumps(dict(base, object="chat.completion.chunk", choices=[c])) for c in chunks)
        self._send(200, "text/event-stream", (events + "data: [DONE]\n\n").encode())

    def log_message(self, fmt, *args):  # request lines only, never bodies
        if "/healthz" not in str(args[0] if args else ""):
            super().log_message(fmt, *args)


def main(argv):
    if argv[1:] in (["status"], ["free"]):
        print(answer(argv[1], Kube()))
        return 0
    if argv[1:]:
        print("usage: ops.py [status|free]", file=sys.stderr)
        return 2
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
