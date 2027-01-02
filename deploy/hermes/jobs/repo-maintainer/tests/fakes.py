"""Fakes for the repo maintainer tests. Offline, standard library only. Moved from the swarm engine's tests (spec 28 step 2).

- FakeGateway: stands in for the chat model (POST /v1/chat/completions) and for the model behind the Haiku wrapper (POST /haiku).
- FakeOpenViking: the OpenViking MCP endpoint.
- write_fake_haiku(): a bash script that plays the spec 12 wrapper (logs start and end, FAKE_HAIKU_EXIT, else asks the gateway)."""
import http.server, json, os, shlex, sys, threading, time


def _serve(handler):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _send_json(h, code, obj):
    body = json.dumps(obj).encode()
    h.send_response(code)
    h.send_header("Content-Type", "application/json")
    h.send_header("Content-Length", str(len(body)))
    h.end_headers()
    h.wfile.write(body)


class FakeGateway:
    """Fake model server. `reply` maps a prompt to text (or to a dict, which is sent as the raw JSON body)."""

    def __init__(self, reply, delay=0.05):
        self.reply = reply
        self.delay = delay
        self.lock = threading.Lock()
        self.in_flight = self.peak = self.chat_calls = self.rejected = self.haiku_calls = 0
        self.chat_prompts, self.haiku_prompts, self.auth = [], [], []
        gw = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if self.path == "/v1/chat/completions":
                    return gw._chat(self, raw)
                if self.path == "/haiku":
                    return gw._haiku(self, raw)
                _send_json(self, 404, {"error": "no such route"})

        self.server = _serve(Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def _chat(self, h, raw):
        with self.lock:
            reject = self.in_flight >= 2
            if reject:
                self.rejected += 1
            else:
                self.in_flight += 1
                self.peak = max(self.peak, self.in_flight)
                self.chat_calls += 1
                self.auth.append(h.headers.get("Authorization", ""))
        if reject:
            return _send_json(h, 429, {"error": {"message": "too many requests in flight"}})
        try:
            prompt = json.loads(raw)["messages"][0]["content"]
            with self.lock:
                self.chat_prompts.append(prompt)
            time.sleep(self.delay)
            out = self.reply(prompt)
            if isinstance(out, dict):
                return _send_json(h, 200, out)
            return _send_json(h, 200, {"choices": [{"message": {"content": out}}], "usage": {"total_tokens": 10}})
        finally:
            with self.lock:
                self.in_flight -= 1

    def _haiku(self, h, raw):
        prompt = raw.decode()
        with self.lock:
            self.haiku_calls += 1
            self.haiku_prompts.append(prompt)
        time.sleep(self.delay)
        body = str(self.reply(prompt)).encode()
        h.send_response(200)
        h.send_header("Content-Type", "text/plain")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class FakeOpenViking:
    """Fake OpenViking MCP endpoint (POST /mcp) for the memory calls: initialize, notifications/initialized and tools/call, answered
    as server-sent events. `find` answers `find_text`; `read` answers read_texts[uri]; `remember` answers isError false unless
    remember_error is set; find_error makes find answer isError true. Every tools/call is recorded as (name, arguments) and every
    X-API-Key header as keys."""

    def __init__(self, find_text="", read_texts=None, remember_error=False, find_error=False):
        self.find_text, self.read_texts = find_text, dict(read_texts or {})
        self.remember_error, self.find_error = remember_error, find_error
        self.calls, self.keys, self.lock = [], [], threading.Lock()
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
                with fake.lock:
                    fake.keys.append(self.headers.get("X-API-Key"))
                msg = json.loads(raw or b"{}")
                if "id" not in msg:  # notifications get no JSON-RPC reply
                    self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers()
                    return
                body = b"event: message\r\ndata: " + json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": fake._result(msg)}).encode() + b"\r\n\r\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Mcp-Session-Id", "fake-session")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = _serve(Handler)
        self.url = "http://127.0.0.1:%d/mcp" % self.server.server_address[1]

    def _result(self, msg):
        if msg.get("method") == "initialize":
            return {"protocolVersion": "2025-03-26", "capabilities": {}, "serverInfo": {"name": "fake-openviking", "version": "1"}}
        name, args = msg["params"]["name"], msg["params"].get("arguments", {})
        with self.lock:
            self.calls.append((name, args))
        if name == "find":
            return {"isError": self.find_error, "content": [{"type": "text", "text": self.find_text}]}
        if name == "read":
            return {"isError": False, "content": [{"type": "text", "text": self.read_texts.get(args.get("uri"), "")}]}
        if name == "remember":
            return {"isError": self.remember_error, "content": []}
        return {"isError": True, "content": [{"type": "text", "text": "unknown tool"}]}

    def calls_named(self, name):
        with self.lock:
            return [a for n, a in self.calls if n == name]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


PY_ASK = ("import sys, urllib.request\n"
          "req = urllib.request.Request(sys.argv[1], data=sys.stdin.buffer.read(), method='POST')\n"
          "sys.stdout.write(urllib.request.urlopen(req, timeout=20).read().decode())\n")


def write_fake_haiku(path, log, gateway_url):
    """Fake claude-haiku.sh. Every call appends `start <ns>` and `end <ns>` to `log` (peak concurrency is computed from
    these). FAKE_HAIKU_EXIT, when set, makes the call exit with that code; otherwise the prompt on stdin is answered
    by the fake gateway."""
    script = ("#!/bin/bash\n"
              "# Fake claude-haiku wrapper for the maintainer tests.\n"
              "echo \"start $(date +%s%N)\" >> " + shlex.quote(log) + "\n"
              "if [ -n \"${FAKE_HAIKU_EXIT:-}\" ]; then\n"
              "  echo \"end $(date +%s%N)\" >> " + shlex.quote(log) + "\n"
              "  echo \"fake wrapper exit $FAKE_HAIKU_EXIT\" >&2\n"
              "  exit \"$FAKE_HAIKU_EXIT\"\n"
              "fi\n"
              + shlex.quote(sys.executable) + " -I -c " + shlex.quote(PY_ASK) + " " + shlex.quote(gateway_url + "/haiku") + "\n"
              "rc=$?\n"
              "echo \"end $(date +%s%N)\" >> " + shlex.quote(log) + "\n"
              "exit $rc\n")
    with open(path, "w") as f:
        f.write(script)
    os.chmod(path, 0o755)
