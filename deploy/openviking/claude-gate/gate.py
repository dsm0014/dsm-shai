"""Relay between Claude Code on the PC and OpenViking (spec 24). Standard library only.

OpenViking allows one API key per user, and Claude Code must share the Hermes user to share its memory. So Claude Code gets its own
key, valid only here, and this relay swaps in the shared key. Revoking Claude Code means changing GATE_KEY; Hermes is not affected.

The shared key has the admin role, so the relay also limits what it can be used for: an allowlist of REST paths, and an allowlist of
MCP tools. Without the second one, the MCP tool list_users would hand the shared key to the caller. Nothing that deletes or
rewrites memory is allowed. Logs carry method, path and status only: no query, no body, no key.
"""
import hmac
import http.client
import json
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 32 * 1024 * 1024
PATHS = (
    ("GET", re.compile(r"/(health|ready)")),
    ("GET", re.compile(r"/api/v1/(content/read|fs/ls|skills|system/status)")),
    ("POST", re.compile(r"/api/v1/search/(find|recall|search)")),
    ("GET", re.compile(r"/api/v1/sessions/[A-Za-z0-9_-]+(/context)?")),
    ("POST", re.compile(r"/api/v1/sessions(/[A-Za-z0-9_-]+/(messages|messages/batch|commit))?")),
    ("PATCH", re.compile(r"/api/v1/sessions/[A-Za-z0-9_-]+/config")),   # the session's auto-commit policy
    ("POST", re.compile(r"/mcp")),
    ("GET", re.compile(r"/mcp")),
    ("DELETE", re.compile(r"/mcp")),      # ends the caller's own MCP transport session; deletes no memory
)
MCP_METHODS = {"initialize", "ping", "tools/list", "tools/call"}
MCP_TOOLS = {"find", "search", "read", "list", "tree", "grep", "glob", "remember", "health"}
REQUEST_HEADERS = ("content-type", "accept", "user-agent", "mcp-protocol-version", "mcp-session-id", "last-event-id",
                   "x-openviking-actor-peer")
RESPONSE_HEADERS = ("content-type", "mcp-session-id", "cache-control", "retry-after")


def path_allowed(method, path):
    return any(method == m and p.fullmatch(path) for m, p in PATHS)


def mcp_refusal(body):
    """Why this MCP message may not pass, or None. Anything that is not understood is refused."""
    try:
        message = json.loads(body)
    except ValueError:
        return "body is not JSON"
    if not isinstance(message, dict):
        return "batches are not allowed"
    method = message.get("method")
    if method is None:
        return "not a request"
    if not isinstance(method, str):
        return "bad method"
    if method.startswith("notifications/"):
        return None
    if method not in MCP_METHODS:
        return "method not allowed"
    if method == "tools/call":
        params = message.get("params")
        name = params.get("name") if isinstance(params, dict) else None
        if not isinstance(name, str) or name not in MCP_TOOLS:
            return "tool not allowed through the Claude Code relay"
    return None


def filter_tools(text, content_type):
    """Hide the refused tools from a tools/list answer (JSON or one-message-per-event SSE)."""
    def keep(raw):
        message = json.loads(raw)
        tools = message.get("result", {}).get("tools")
        if isinstance(tools, list):
            message["result"]["tools"] = [t for t in tools if t.get("name") in MCP_TOOLS]
        return json.dumps(message)
    if "text/event-stream" not in content_type:
        return keep(text)
    return "\n".join("data: " + keep(l[5:]) if l.startswith("data:") and l[5:].strip() else l for l in text.split("\n"))


class Gate(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 180

    def log_message(self, fmt, *args):
        pass

    def reply(self, status, body, ctype="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.log_status(status)

    def log_status(self, status):
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            return                            # a probe every few seconds would bury the rest
        path = path if path_allowed(self.command, path) else "(refused path)"
        print(self.command, re.sub(r"/sessions/[^/]+", "/sessions/<id>", path), status, file=sys.stderr, flush=True)

    def refuse(self, status, message):
        self.close_connection = True      # the body may be unread
        self.reply(status, json.dumps({"status": "error", "error": {"code": "GATE_REFUSED", "message": message}}).encode())

    def handle_any(self):
        path = self.path.split("?", 1)[0]
        if path == "/healthz" and self.command == "GET":
            return self.reply(200, b'{"ok": true}')
        given = self.headers.get("Authorization", "")
        given = given[7:] if given[:7].lower() == "bearer " else self.headers.get("X-API-Key", "")
        if not hmac.compare_digest(given.strip().encode(), self.server.gate_key.encode()):
            return self.refuse(401, "unknown key")
        if not path_allowed(self.command, path):
            return self.refuse(403, "path not allowed")
        if self.headers.get("Transfer-Encoding"):
            return self.refuse(411, "send Content-Length")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.refuse(400, "bad Content-Length")
        if not 0 <= length <= MAX_BODY:
            return self.refuse(413, "body too large")
        body = self.rfile.read(length) if length else b""
        listing = False
        if path == "/mcp" and self.command == "POST":
            why = mcp_refusal(body)
            if why:
                message = json.loads(body) if why.startswith(("tool ", "method ")) else {}
                if message.get("id") is None:
                    return self.refuse(403, why)
                return self.reply(200, json.dumps({"jsonrpc": "2.0", "id": message["id"],
                                                   "error": {"code": -32601, "message": why}}).encode())
            listing = json.loads(body).get("method") == "tools/list"
        self.forward(body, listing)

    def forward(self, body, listing):
        up = self.server.upstream
        headers = {h: self.headers[h] for h in REQUEST_HEADERS if self.headers.get(h)}
        headers["X-API-Key"] = self.server.shared_key
        conn = http.client.HTTPConnection(up.hostname, up.port or 80, timeout=self.timeout)
        try:
            conn.request(self.command, self.path, body=body or None, headers=headers)
            resp = conn.getresponse()
        except OSError:
            conn.close()
            return self.refuse(502, "OpenViking is not reachable")
        try:
            ctype = resp.getheader("Content-Type", "")
            filtered = None
            if listing and resp.status == 200:
                try:
                    filtered = filter_tools(resp.read().decode(), ctype).encode()
                except (ValueError, AttributeError):
                    return self.refuse(502, "unreadable tool list")
            self.send_response(resp.status)
            for h in RESPONSE_HEADERS:
                if resp.getheader(h):
                    self.send_header(h, resp.getheader(h))
            length = str(len(filtered)) if filtered is not None else resp.getheader("Content-Length")
            bodyless = resp.status in (204, 304)
            if length is not None:
                self.send_header("Content-Length", length)
            elif not bodyless:
                self.send_header("Connection", "close")      # a stream of unknown length ends with the connection
                self.close_connection = True
            self.end_headers()
            self.log_status(resp.status)
            if filtered is not None:
                self.wfile.write(filtered)
                return
            while chunk := resp.read1(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
        except OSError:
            self.close_connection = True
        finally:
            conn.close()

    do_GET = do_POST = do_PATCH = do_DELETE = handle_any


def make_server(address, upstream, gate_key, shared_key):
    if len(gate_key) < 32 or not shared_key:
        raise SystemExit("gate: GATE_KEY (32 characters or more) and OPENVIKING_SHARED_KEY are required")
    server = ThreadingHTTPServer(address, Gate)
    server.daemon_threads = True
    server.upstream, server.gate_key, server.shared_key = urllib.parse.urlsplit(upstream), gate_key, shared_key
    return server


if __name__ == "__main__":
    make_server((os.environ.get("GATE_HOST", "0.0.0.0"), int(os.environ.get("GATE_PORT", "8080"))),
                os.environ.get("OPENVIKING_URL", "http://openviking.openviking.svc:1933"),
                os.environ.get("GATE_KEY", "").strip(), os.environ.get("OPENVIKING_SHARED_KEY", "").strip()).serve_forever()
