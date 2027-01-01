"""Offline tests for scripts/offsite.sh, restore-drill.sh and notify.sh (spec 23). A second local restic repository stands in for the
bucket, so they need restic; they are skipped without it. Run: python3 -I -m unittest discover -s scripts/tests -p 'test_*.py'"""
import http.server, io, os, pathlib, shutil, subprocess, tarfile, tempfile, threading, unittest, urllib.parse

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent
RESTIC = shutil.which("restic") or os.path.expanduser("~/.local/bin/restic")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "STATUS_DIR": str(self.state), "TMPDIR": str(self.tmp)}

    def sh(self, script, *args):
        return subprocess.run(["bash", str(SCRIPTS / script), *args], env=self.env, capture_output=True, text=True, timeout=90)

    def read(self, name):
        p = self.state / name
        return p.read_text() if p.exists() else ""


@unittest.skipUnless(os.access(RESTIC, os.X_OK), "restic is not installed")
class OffsiteTest(Base):
    def setUp(self):
        super().setUp()
        (self.tmp / "pw").write_text("test")
        self.local, self.off = str(self.tmp / "local"), str(self.tmp / "offsite-secret-name")
        self.env.update(RESTIC=RESTIC, RESTIC_REPOSITORY=self.local, RESTIC_PASSWORD_FILE=str(self.tmp / "pw"),
                        SPACES_ENV=str(self.tmp / "spaces.env"), KUBECTL="false")
        self.restic(self.local, "init")
        self.restic(self.off, "init", "--from-repo", self.local, "--from-password-file", str(self.tmp / "pw"), "--copy-chunker-params")
        self.configure(self.off)
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as t:
            t.addfile(tarfile.TarInfo("hello"), io.BytesIO())
        self.save("app", "app.tar", buf.getvalue())
        self.save("db", "db.dump", b"PGDMP fake")

    def configure(self, repo):
        (self.tmp / "spaces.env").write_text(f"AWS_ACCESS_KEY_ID=id-x\nAWS_SECRET_ACCESS_KEY='secret-x'\nRESTIC_OFFSITE_REPOSITORY={repo}\n")

    def restic(self, repo, *args, data=b""):
        r = subprocess.run([RESTIC, "-r", repo, "--password-file", str(self.tmp / "pw"), *args], input=data, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def save(self, tag, name, data):
        self.restic(self.local, "backup", "--stdin", "--stdin-filename", name, "--tag", tag, data=data)

    def test_copy_then_drill(self):
        r = self.sh("offsite.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("2 new snapshots, 2 in total", r.stdout)
        self.assertTrue(self.read("offsite-last-success"))
        d = self.sh("restore-drill.sh")
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertEqual(d.stdout.count("checksum matches"), 2)
        self.assertTrue(self.read("restore-drill-last-result").startswith("ok "))
        self.assertEqual(list(self.tmp.glob("dsm-restore-drill.*")), [])

    def test_not_configured_skips(self):
        (self.tmp / "spaces.env").unlink()
        for s in ("offsite.sh", "restore-drill.sh"):
            r = self.sh(s)
            self.assertEqual(r.returncode, 0)
            self.assertIn("SKIPPED", r.stdout)
        self.assertFalse(self.read("offsite-last-success"))

    def run_backup(self, kubectl):
        """backup.sh against a fake kubectl, so no workload is touched."""
        fake = self.tmp / "bin"
        fake.mkdir()
        (fake / "kubectl").write_text("#!/bin/sh\n" + kubectl)
        (fake / "kubectl").chmod(0o755)
        (self.tmp / "age").write_text("key")
        self.env.update(PATH=f"{fake}:{self.env['PATH']}", SOPS_AGE_KEY_FILE=str(self.tmp / "age"), MIN_FREE_GB="0")
        return self.sh("backup.sh")

    def test_backup_keeps_local_success_when_the_copy_fails(self):
        self.configure(self.off + "-gone")
        r = self.run_backup("echo data\n")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertTrue(self.read("last-success"))
        self.assertFalse(self.read("offsite-last-success"))
        self.assertNotIn("Local backup failed", self.read("notify.log"))

    def test_backup_reports_a_local_failure(self):
        r = self.run_backup("exit 1\n")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(self.read("last-success"))
        self.assertIn("critical: Local backup failed", self.read("notify.log"))

    def test_copy_failure_is_loud_and_hides_the_address(self):
        self.configure(self.off + "-gone")
        r = self.sh("offsite.sh")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(self.read("offsite-last-result").startswith("failed "))
        self.assertIn("critical: Off-PC backup failed", self.read("notify.log"))
        self.assertNotIn("offsite-secret-name", r.stdout + r.stderr)
        self.assertNotIn("secret-x", r.stdout + r.stderr)

    def test_drill_finds_truncated_archive_and_missing_copy(self):
        self.save("bad", "bad.tar", b"x" * 2000)
        self.assertEqual(self.sh("offsite.sh").returncode, 0)
        self.save("late", "late.txt", b"never copied")
        r = self.sh("restore-drill.sh")
        self.assertEqual(r.returncode, 1)
        self.assertIn("bad/bad.tar: unreadable archive", r.stdout)
        self.assertIn("late/late.txt: missing off the PC", r.stdout)
        self.assertIn("Restore drill failed", self.read("notify.log"))
        self.assertEqual(list(self.tmp.glob("dsm-restore-drill.*")), [])


class NotifyTest(Base):
    def serve(self, status, body):
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append((self.path, urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())))
                self.send_response(status); self.end_headers(); self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        conf = self.tmp / "telegram.env"
        conf.write_text("TELEGRAM_BOT_TOKEN=1:tok\nTELEGRAM_CHAT_ID=42\n")
        self.env.update(TELEGRAM_ENV_FILE=str(conf), TELEGRAM_API_BASE=f"http://127.0.0.1:{srv.server_port}")
        return seen

    def test_inert_without_config(self):
        r = self.sh("notify.sh", "warn", "t", "b")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "telegram not configured"))
        self.assertIn("warn: t | b", self.read("notify.log"))

    def test_sends(self):
        seen = self.serve(200, b'{"ok":true}')
        r = self.sh("notify.sh", "critical", 'quote " & <b>', "line1\nline2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(seen, [("/bot1:tok/sendMessage", {"chat_id": ["42"], "text": ['[CRITICAL] quote " & <b>\n\nline1\nline2']})])

    def test_refused_is_an_error_without_the_token(self):
        self.serve(401, b'{"ok":false,"description":"Unauthorized bot1:tok"}')
        r = self.sh("notify.sh", "info", "t")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Unauthorized", r.stderr)
        self.assertNotIn("1:tok", r.stdout + r.stderr + self.read("notify.log"))

    def test_bad_level(self):
        self.assertEqual(self.sh("notify.sh", "loud", "t").returncode, 2)


if __name__ == "__main__":
    unittest.main()
