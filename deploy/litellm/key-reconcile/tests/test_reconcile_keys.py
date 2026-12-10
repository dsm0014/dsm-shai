"""reconcile_keys: validation, request shape, retry policy and exit codes. Offline: a local HTTP server plays LiteLLM."""
import io, json, os, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import reconcile_keys as rk  # noqa: E402


def write_keys(doc):
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(doc, f)
    return path


class Gateway:
    """Scripted LiteLLM: `script` maps (method, path) to a list of (status, body) returned in order."""

    def __init__(self, script):
        self.script, self.seen = script, []
        gw = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _go(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                gw.seen.append((method, self.path, self.headers.get("Authorization"), json.loads(raw) if raw else None))
                steps = gw.script.get((method, self.path), [])
                status, body = steps.pop(0) if steps else (200, {})
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._go("GET")

            def do_POST(self):
                self._go("POST")

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Validation(unittest.TestCase):
    def test_valid_file_is_parsed_and_sorted(self):
        p = write_keys({"keys": [{"key_alias": "openviking", "models": ["embed", "chat", "chat"]}]})
        self.assertEqual(rk.load_desired(p), [("openviking", ["chat", "embed"])])

    def test_rejects_bad_alias_and_model_names(self):
        for doc in ({"keys": [{"key_alias": "../x", "models": ["chat"]}]},
                    {"keys": [{"key_alias": "a", "models": ["chat\"}"]}]},
                    {"keys": [{"key_alias": "a", "models": []}]},
                    {"keys": [{"key_alias": "a", "models": ["chat"]}, {"key_alias": "a", "models": ["embed"]}]},
                    {"keys": []}):
            with self.assertRaises(rk.ConfigError):
                rk.load_desired(write_keys(doc))

    def test_update_body_shape(self):
        self.assertEqual(rk.update_body("openviking", ["chat", "embed"]),
                         {"key_alias": "openviking", "models": ["chat", "embed"]})


class Retry(unittest.TestCase):
    def test_retries_503_then_succeeds_with_a_5s_sleep(self):
        gw = Gateway({("POST", "/key/update"): [(503, {}), (200, {"key_alias": "openviking"})]})
        try:
            sleeps = []
            rk.apply_key(gw.url, "k", "openviking", ["chat"], sleep=sleeps.append)
            self.assertEqual(sleeps, [5])
            self.assertEqual(len([s for s in gw.seen if s[1] == "/key/update"]), 2)
        finally:
            gw.close()

    def test_403_fails_at_once(self):
        gw = Gateway({("POST", "/key/update"): [(403, {})]})
        try:
            sleeps = []
            with self.assertRaises(rk.ApplyError) as cm:
                rk.apply_key(gw.url, "k", "openviking", ["chat"], sleep=sleeps.append)
            self.assertEqual(cm.exception.code, 403)
            self.assertEqual(sleeps, [])
        finally:
            gw.close()

    def test_gives_up_after_three_attempts(self):
        gw = Gateway({("POST", "/key/update"): [(500, {})] * 3})
        try:
            sleeps = []
            with self.assertRaises(rk.ApplyError):
                rk.apply_key(gw.url, "k", "openviking", ["chat"], sleep=sleeps.append)
            self.assertEqual(sleeps, [5, 5])
        finally:
            gw.close()


class Main(unittest.TestCase):
    def run_main(self, gw, keys_doc, master="MASTER-SECRET"):
        out, err = io.StringIO(), io.StringIO()
        env = {"LITELLM_MASTER_KEY": master, "LITELLM_URL": gw.url, "KEYS_FILE": write_keys(keys_doc)}
        code = rk.main(env, out=out, err=err, sleep=lambda s: None)
        return code, out.getvalue(), err.getvalue()

    def test_applies_allowlist_with_master_key_and_exits_0(self):
        gw = Gateway({})
        try:
            code, out, err = self.run_main(gw, {"keys": [{"key_alias": "openviking", "models": ["embed", "chat"]}]})
            self.assertEqual(code, 0)
            self.assertIn("ok    openviking models=chat,embed", out)
            self.assertNotIn("MASTER-SECRET", out + err)
            method, path, auth, body = gw.seen[-1]
            self.assertEqual((method, path), ("POST", "/key/update"))
            self.assertEqual(auth, "Bearer MASTER-SECRET")
            self.assertEqual(body, {"key_alias": "openviking", "models": ["chat", "embed"]})
        finally:
            gw.close()

    def test_unknown_key_is_reported_and_other_keys_still_apply(self):
        gw = Gateway({("POST", "/key/update"): [(404, {}), (200, {})]})
        try:
            doc = {"keys": [{"key_alias": "ghost", "models": ["chat"]}, {"key_alias": "openviking", "models": ["chat"]}]}
            code, out, err = self.run_main(gw, doc)
            self.assertEqual(code, 1)
            self.assertIn("FAIL  ghost: HTTP 404", err)
            self.assertIn("/key/generate", err)
            self.assertIn("ok    openviking", out)
        finally:
            gw.close()

    def test_missing_master_key_fails_before_any_call(self):
        gw = Gateway({})
        try:
            code, _, err = self.run_main(gw, {"keys": [{"key_alias": "a", "models": ["chat"]}]}, master="")
            self.assertEqual(code, 1)
            self.assertEqual(gw.seen, [])
        finally:
            gw.close()

    def test_gateway_down_exits_1(self):
        out, err = io.StringIO(), io.StringIO()
        env = {"LITELLM_MASTER_KEY": "k", "LITELLM_URL": "http://127.0.0.1:9", "KEYS_FILE": write_keys(
            {"keys": [{"key_alias": "a", "models": ["chat"]}]})}
        self.assertEqual(rk.main(env, out=out, err=err, sleep=lambda s: None), 1)
        self.assertIn("gateway not reachable", err.getvalue())


if __name__ == "__main__":
    unittest.main()
