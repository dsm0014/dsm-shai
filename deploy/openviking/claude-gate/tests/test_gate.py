"""Offline tests for the Claude Code relay (spec 24): a fake OpenViking records what reaches it."""
import http.client, json, sys, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gate  # noqa: E402

KEY = "k" * 40


class Fake(BaseHTTPRequestHandler):
    seen = []
    answer = (200, "application/json", b'{"ok":1}')

    def log_message(self, *a):
        pass

    def any(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Fake.seen.append((self.command, self.path, dict(self.headers), body))
        status, ctype, out = Fake.answer
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = do_DELETE = any


class GateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        cls.gate = gate.make_server(("127.0.0.1", 0), "http://127.0.0.1:%d" % cls.fake.server_port, KEY, "shared")
        for s in (cls.fake, cls.gate):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for s in (cls.gate, cls.fake):
            s.shutdown()
            s.server_close()

    def setUp(self):
        Fake.seen = []
        Fake.answer = (200, "application/json", b'{"ok":1}')

    def call(self, method, path, body=None, key=KEY, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.gate.server_port, timeout=10)
        if key:
            headers["Authorization"] = "Bearer " + key
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
        r = c.getresponse()
        out = r.status, r.read().decode()
        c.close()
        return out

    def tool(self, name):
        return self.call("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": {}}})

    def test_swaps_the_key_and_drops_identity_headers(self):
        self.assertEqual(self.call("POST", "/api/v1/search/find", {"query": "x"}, **{"X-OpenViking-User": "other"})[0], 200)
        sent = {k.lower(): v for k, v in Fake.seen[0][2].items()}
        self.assertEqual(sent["x-api-key"], "shared")
        self.assertNotIn("authorization", sent)
        self.assertNotIn("x-openviking-user", sent)

    def test_wrong_or_missing_key(self):
        for key in (None, "nope", "shared"):
            self.assertEqual(self.call("GET", "/api/v1/fs/ls?uri=viking://", key=key)[0], 401)
        self.assertEqual(Fake.seen, [])

    def test_refused_paths(self):
        for method, path in (("GET", "/api/v1/admin/accounts"), ("GET", "/api/v1/admin/accounts/hermes/users"),
                             ("POST", "/api/v1/content/write"), ("DELETE", "/api/v1/fs?uri=viking://user"), ("GET", "/webdav/"),
                             ("GET", "/api/v1/fs/ls/../../admin/accounts"), ("GET", "/api/v1/sessions/..%2f..%2fadmin"),
                             ("DELETE", "/api/v1/sessions/abc"), ("GET", "http://x/api/v1/fs/ls")):
            self.assertEqual(self.call(method, path)[0], 403, path)
        self.assertEqual(Fake.seen, [])

    def test_mcp_tools(self):
        self.assertEqual(self.tool("find")[1], '{"ok":1}')
        Fake.seen = []
        for name in ("list_users", "forget", "write", "edit", "set_acl", "invoke_mcp_tool", "privacy_resolve", "add_resource"):
            status, body = self.tool(name)
            self.assertIn("error", json.loads(body), name)
        self.assertEqual(Fake.seen, [])

    def test_mcp_refuses_what_it_cannot_read(self):
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_users"}}
        for body in ([call], {"id": 1}, {"id": 1, "method": "resources/list"}, {"id": 1, "method": "tools/call"}, {"id": 1, "method": 5}):
            self.call("POST", "/mcp", body)
        self.assertEqual(Fake.seen, [])

    def test_tool_list_is_filtered_json_and_sse(self):
        listing = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "find"}, {"name": "list_users"}]}})
        for ctype, out in (("application/json", listing), ("text/event-stream", "event: message\r\ndata: %s\r\n\r\n" % listing)):
            Fake.answer = (200, ctype, out.encode())
            status, body = self.call("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(status, 200)
            self.assertIn("find", body)
            self.assertNotIn("list_users", body)

    def test_weak_key_refuses_to_start(self):
        with self.assertRaises(SystemExit):
            gate.make_server(("127.0.0.1", 0), "http://x", "", "shared")


if __name__ == "__main__":
    unittest.main()
