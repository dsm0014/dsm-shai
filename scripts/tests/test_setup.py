"""Offline tests for scripts/setup-telegram.sh, heartbeat.sh and setup-heartbeat.sh (spec 23), against a fake Telegram and a fake
monitor on localhost. The encryption test needs sops and is skipped without it."""
import http.server, json, os, pathlib, re, shutil, stat, subprocess, tempfile, threading, unittest, urllib.parse

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent
SOPS = shutil.which("sops", path=os.environ["PATH"] + ":" + os.path.expanduser("~/.local/bin"))
TOKEN = "123456:" + "A" * 35


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.requests, self.updates, self.status = [], [], 200
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def handle_any(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                outer.requests.append((self.path, urllib.parse.parse_qs(body)))
                if not self.path.startswith("/bot"):
                    ans, code = {}, outer.status
                elif not self.path.startswith(f"/bot{TOKEN}/"):
                    ans, code = {"ok": False, "description": "Unauthorized"}, 401
                elif "getMe" in self.path:
                    ans, code = {"ok": True, "result": {"username": "test_bot"}}, 200
                elif "getUpdates" in self.path:
                    ans, code = {"ok": True, "result": list(outer.updates)}, 200
                else:
                    ans, code = {"ok": True, "result": {}}, 200
                self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(ans).encode())
            do_GET = do_POST = handle_any

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        self.url = f"http://127.0.0.1:{srv.server_port}"
        self.conf = self.tmp / ".config/dsm-shai"
        self.env = {"PATH": os.environ["PATH"] + (":" + os.path.dirname(SOPS) if SOPS else ""), "HOME": str(self.tmp)}

    def run_script(self, name, text=""):
        return subprocess.run(["bash", str(SCRIPTS / name)], env=self.env, input=text, capture_output=True, text=True, timeout=60)


@unittest.skipUnless(SOPS, "sops is not installed")
class TelegramSetupTest(Base):
    def setUp(self):
        super().setUp()
        self.tree = self.tmp / "tree"
        (self.tree / "deploy/secrets").mkdir(parents=True)
        shutil.copy(SCRIPTS.parent / ".sops.yaml", self.tree)
        self.list = self.tree / "deploy/secrets/kustomization.yaml"
        self.list.write_text("resources:\n  - grafana-admin.sops.yaml\n")
        self.env.update(TELEGRAM_API_BASE=self.url, SETUP_TREE=str(self.tree), WAIT_S="6")

    def setup(self, token=TOKEN, chats=()):
        """Run the script; once it shows the code, let each (chat id, type, right code?) send a message."""
        p = subprocess.Popen(["bash", str(SCRIPTS / "setup-telegram.sh")], env=self.env, text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        p.stdin.write(token + "\n"); p.stdin.close()
        out = ""
        for line in p.stdout:
            out += line
            m = re.search(r"send this code: (\d+)", line)
            if m:
                self.updates = [{"message": {"chat": {"id": i, "type": t}, "text": m[1] if ok else "hello"}} for i, t, ok in chats]
        p.stdout.close()
        self.assertNotIn(token, out)
        return p.wait(60), out

    def test_whole_flow_picks_the_chat_with_the_code(self):
        rc, out = self.setup(chats=[(666, "private", False), (-5, "group", True), (42, "private", True)])
        self.assertEqual(rc, 0, out)
        env = self.conf / "telegram.env"
        self.assertEqual(env.read_text(), f"TELEGRAM_BOT_TOKEN={TOKEN}\nTELEGRAM_CHAT_ID=42\n")
        self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)
        self.assertEqual([q["chat_id"] for p, q in self.requests if p.endswith("sendMessage")], [["42"]])
        secret = (self.tree / "deploy/secrets/alertmanager-telegram.sops.yaml").read_text()
        self.assertNotIn(TOKEN, secret)
        self.assertRegex(secret, r"bot-token: ENC\[")
        self.assertRegex(secret, r"chat-id: ENC\[")
        self.assertIn("name: alertmanager-telegram", secret)
        self.assertEqual(self.setup(chats=[(42, "private", True)])[0], 0)     # a second run does not list the file twice
        self.assertEqual(self.list.read_text().count("alertmanager-telegram"), 1)

    def test_nothing_is_written_without_the_code(self):
        rc, out = self.setup(chats=[(666, "private", False)])
        self.assertEqual(rc, 1)
        self.assertIn("no message with the code arrived", out)
        self.assertFalse(self.conf.exists())

    def test_wrong_tokens(self):
        for token in ("nonsense", "999:" + "B" * 35):
            self.assertEqual(self.setup(token=token)[0], 1)
        self.assertFalse(self.conf.exists())


class HeartbeatTest(Base):
    def test_inert_without_config(self):
        r = self.run_script("heartbeat.sh")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "heartbeat not configured"))

    def test_setup_then_call_then_failure(self):
        self.env["HEARTBEAT_SCHEME"] = "http"
        r = self.run_script("setup-heartbeat.sh", self.url + "/ping/secret-id\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(stat.S_IMODE((self.conf / "heartbeat.env").stat().st_mode), 0o600)
        self.assertEqual(self.run_script("heartbeat.sh").returncode, 0)
        self.assertEqual([p for p, _ in self.requests], ["/ping/secret-id"] * 2)
        self.status = 404
        bad = self.run_script("heartbeat.sh")
        self.assertEqual(bad.returncode, 1)
        self.assertNotIn("secret-id", r.stdout + r.stderr + bad.stdout + bad.stderr)

    def test_setup_refuses_a_bad_address_and_keeps_the_old_one(self):
        self.conf.mkdir(parents=True)
        (self.conf / "heartbeat.env").write_text("HEARTBEAT_URL=old\n")
        self.assertEqual(self.run_script("setup-heartbeat.sh", "http://plain.example/x\n").returncode, 1)
        self.env["HEARTBEAT_SCHEME"] = "http"; self.status = 500
        self.assertEqual(self.run_script("setup-heartbeat.sh", self.url + "/x\n").returncode, 1)
        self.assertEqual([p.name for p in self.conf.iterdir()], ["heartbeat.env"])
        self.assertEqual((self.conf / "heartbeat.env").read_text(), "HEARTBEAT_URL=old\n")


if __name__ == "__main__":
    unittest.main()
