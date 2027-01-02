"""run.sh waits for the egress proxy, because a new pod is refused until the firewall rules know its address. Offline."""
import http.server, os, shutil, socket, subprocess, tempfile, threading, time, unittest

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "run.sh")


class Refuses(http.server.BaseHTTPRequestHandler):
    """Squid answers a direct request with an error page. That still proves that the pod may connect."""
    def do_GET(self):
        self.send_error(400)

    def log_message(self, *a):
        pass


class Start(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        shutil.copy(RUN, self.dir)
        with open(os.path.join(self.dir, "lib.py"), "w") as f:
            f.write("def redact(s):\n    return s\n")
        with open(os.path.join(self.dir, "maintain.py"), "w") as f:
            f.write("print('pass started')\n")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def run_sh(self, **env):
        base = {k: v for k, v in os.environ.items() if k.upper() != "HTTPS_PROXY"}
        t0 = time.monotonic()
        r = subprocess.run(["bash", os.path.join(self.dir, "run.sh")], capture_output=True, text=True, timeout=60,
                           env=dict(base, MAINT_STATE=self.dir, MAINT_PROXY_SLEEP="0.1", **env))
        return r, time.monotonic() - t0

    def test_waits_until_the_proxy_answers(self):
        server = []

        def open_later():
            time.sleep(1)
            server.append(http.server.HTTPServer(("127.0.0.1", self.port), Refuses))
            server[0].serve_forever()
        threading.Thread(target=open_later, daemon=True).start()
        r, took = self.run_sh(HTTPS_PROXY="http://127.0.0.1:%d" % self.port, MAINT_PROXY_TRIES="200")
        self.addCleanup(server[0].server_close)
        self.addCleanup(server[0].shutdown)
        self.assertEqual((r.returncode, r.stdout), (0, "pass started\n"))
        self.assertGreaterEqual(took, 1)

    def test_runs_anyway_when_the_proxy_never_answers(self):
        r, _ = self.run_sh(HTTPS_PROXY="http://127.0.0.1:%d" % self.port, MAINT_PROXY_TRIES="3")
        self.assertIn("pass started", r.stdout)

    def test_no_proxy_no_wait(self):
        r, _ = self.run_sh()
        self.assertIn("pass started", r.stdout)


if __name__ == "__main__":
    unittest.main()
