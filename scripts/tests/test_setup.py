"""Offline tests for scripts/setup-telegram.sh, heartbeat.sh and setup-heartbeat.sh (spec 23), against a fake Telegram and a fake
monitor on localhost. The encryption test needs sops and is skipped without it."""
import http.server, json, os, pathlib, re, shutil, stat, subprocess, tempfile, threading, unittest, urllib.parse

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent
SOPS = shutil.which("sops", path=os.environ["PATH"] + ":" + os.path.expanduser("~/.local/bin"))
TOKEN = "123456:" + "A" * 35
RENEWED = "123456:" + "C" * 35      # the same bot after /revoke
OTHER = "777:" + "D" * 35           # another bot
AGE_KEYGEN = shutil.which("age-keygen", path=os.environ["PATH"] + ":" + os.path.expanduser("~/.local/bin"))
PASSED = "- [x] `scripts/hermes-privacy-check.sh` ends with `Separated.`\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.requests, self.updates, self.status, self.polled_by_hermes = [], [], 200, False
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def handle_any(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                outer.requests.append((self.path, urllib.parse.parse_qs(body)))
                if not self.path.startswith("/bot"):
                    ans, code = {}, outer.status
                elif not self.path.startswith(tuple(f"/bot{t}/" for t in (TOKEN, RENEWED, OTHER))):
                    ans, code = {"ok": False, "description": "Unauthorized"}, 401
                elif "getMe" in self.path:
                    ans, code = {"ok": True, "result": {"username": "test_bot"}}, 200
                elif "getUpdates" in self.path:
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    ans, code = {"ok": True, "result": [u for u in outer.updates if u["update_id"] >= int(q.get("offset", ["0"])[0])]}, 200
                    if outer.polled_by_hermes:
                        ans, code = {"ok": False, "description": "Conflict: terminated by other getUpdates request"}, 409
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


class HeartbeatNeedsWatchdogTest(Base):
    def test_silent_when_the_watchdog_has_stopped(self):
        self.conf.mkdir(parents=True)
        (self.conf / "heartbeat.env").write_text(f"HEARTBEAT_URL={self.url}/ping\n")
        state = self.tmp / ".local/state/dsm-shai"
        state.mkdir(parents=True)
        (state / "watchdog.json").write_text("{}")
        self.assertEqual(self.run_script("heartbeat.sh").returncode, 0)
        old = (state / "watchdog.json").stat().st_mtime - 1500
        os.utime(state / "watchdog.json", (old, old))
        r = self.run_script("heartbeat.sh")
        self.assertEqual((r.returncode, len(self.requests)), (1, 1))
        self.assertIn("withheld", r.stderr)


@unittest.skipUnless(SOPS, "sops is not installed")
class TelegramSetupTest(Base):
    def setUp(self):
        super().setUp()
        self.tree = self.tmp / "tree"
        (self.tree / "deploy/secrets").mkdir(parents=True)
        config = (SCRIPTS.parent / ".sops.yaml").read_text()
        if AGE_KEYGEN:      # a throwaway key, so that the tests can open what the script wrote
            key = subprocess.run([AGE_KEYGEN], capture_output=True, text=True, check=True).stdout
            (self.tmp / "key").write_text(key)
            config = re.sub(r"age: age1\w+", "age: " + re.search(r"age1\w+", key)[0], config)
            self.env["SOPS_AGE_KEY_FILE"] = str(self.tmp / "key")
        (self.tree / ".sops.yaml").write_text(config)
        (self.tree / "specs").mkdir()
        self.spec = self.tree / "specs/26-hermes-1x.md"
        self.spec.write_text("# Spec 26\n" + PASSED.replace("[x]", "[ ]"))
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
                self.updates = [{"update_id": 70 + n, "message": {"chat": {"id": i, "type": t}, "text": m[1] if ok else "hello"}}
                                for n, (i, t, ok) in enumerate(chats)]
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

    def secret(self, name):
        out = subprocess.run([SOPS, "-d", "--output-type", "json", str(self.tree / f"deploy/secrets/{name}.sops.yaml")],
                             env=self.env, capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def polls(self):
        return [p for p, _ in self.requests if "getUpdates" in p]

    def test_private_chat_waits_for_the_privacy_check(self):
        rc, out = self.setup(chats=[(42, "private", True)])
        self.assertEqual(rc, 0, out)
        self.assertIn("private Hermes chat stays off", out)
        self.assertFalse((self.tree / "deploy/secrets/hermes-telegram.sops.yaml").exists())
        self.assertNotIn("hermes-telegram", self.list.read_text())
        for almost in ("x" + PASSED, PASSED.replace("Separated.", "Separated. Not yet"), "see: " + PASSED):
            self.spec.write_text(almost)
            self.assertIn("stays off", self.setup(chats=[(42, "private", True)])[1], almost)

    @unittest.skipUnless(AGE_KEYGEN, "age-keygen is not installed")
    def test_one_run_sets_up_both(self):
        self.spec.write_text(PASSED)
        rc, out = self.setup(chats=[(42, "private", True)])
        self.assertEqual(rc, 0, out)
        doc = self.secret("hermes-telegram")
        self.assertEqual((doc["metadata"]["name"], doc["metadata"]["namespace"]), ("hermes-telegram", "hermes"))
        self.assertEqual((doc["stringData"]["bot-token"], doc["stringData"]["user-id"]), (TOKEN, "42"))
        self.assertRegex(doc["stringData"]["changed"], r"^\d{8}T\d{6}$")
        self.assertEqual(self.secret("alertmanager-telegram")["stringData"]["chat-id"], "42")
        self.assertEqual(self.list.read_text().count("hermes-telegram"), 1)
        self.assertIn("offset=71", self.polls()[-1])        # the code is marked as read, so hermes-next does not answer it

    @unittest.skipUnless(AGE_KEYGEN, "age-keygen is not installed")
    def test_rerun_while_hermes_next_reads_the_bot(self):
        self.spec.write_text(PASSED)
        self.assertEqual(self.setup(chats=[(42, "private", True)])[0], 0)
        before, self.polled_by_hermes = len(self.polls()), True
        shutil.rmtree(self.conf)                             # the id must not depend on the file on the PC
        for token in (TOKEN, RENEWED):
            rc, out = self.setup(token=token)
            self.assertEqual(rc, 0, out)
            self.assertNotIn("send this code", out)
            self.assertEqual(self.secret("hermes-telegram")["stringData"]["bot-token"], token)
            self.assertEqual(self.secret("hermes-telegram")["stringData"]["user-id"], "42")
        self.assertEqual(len(self.polls()), before)          # not one read
        self.assertEqual(self.list.read_text().count("hermes-telegram"), 1)
        self.polled_by_hermes = False                        # another bot is free to read
        rc, out = self.setup(token=OTHER, chats=[(42, "private", True)])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.secret("hermes-telegram")["stringData"]["bot-token"], OTHER)
        self.env["SOPS_AGE_KEY_FILE"] = "/nonexistent"       # without the key it cannot tell, so it does not read
        before = len(self.polls())
        rc, out = self.setup()
        self.assertEqual((rc, len(self.polls())), (1, before))
        self.assertIn("Nothing was changed", out)

    def test_another_reader_stops_the_setup(self):
        self.polled_by_hermes = True
        rc, out = self.setup(chats=[(42, "private", True)])
        self.assertEqual(rc, 1)
        self.assertIn("another program using this bot", out)
        self.assertFalse(self.conf.exists())

    def test_nothing_is_written_without_the_code(self):
        rc, out = self.setup(chats=[(666, "private", False)])
        self.assertEqual(rc, 1)
        self.assertIn("no message with the code arrived", out)
        self.assertFalse(self.conf.exists())

    def test_wrong_tokens(self):
        for token in ("nonsense", "999:" + "B" * 35):
            self.assertEqual(self.setup(token=token)[0], 1)
        self.assertFalse(self.conf.exists())


class SpecWordingTest(unittest.TestCase):
    def test_spec_26_still_has_the_line_that_the_script_reads(self):
        spec = (SCRIPTS.parent / "specs/26-hermes-1x.md").read_text()
        self.assertTrue(PASSED in spec or PASSED.replace("[x]", "[ ]") in spec)
        self.assertIn("CHECKED='%s'" % PASSED.strip(), (SCRIPTS / "setup-telegram.sh").read_text())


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
