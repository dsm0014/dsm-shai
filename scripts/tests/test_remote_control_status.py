"""Offline tests for scripts/remote-control-status.sh: fake systemctl, journalctl and claude, no service needed."""
import json, os, stat, subprocess, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "remote-control-status.sh"
PLAN = {"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro", "email": "owner@example.invalid",
        "loginExpiresAt": "2030-01-01T00:00:00.000Z"}


class Status(unittest.TestCase):
    def run_it(self, active="active", sub="running", journal="[t] Ready", auth=PLAN, environ=b"PATH=/bin\0"):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            show = (f"LoadState=loaded\nActiveState={active}\nSubState={sub}\nMainPID=42\nInvocationID=abc\n"
                    "NRestarts=3\nExecMainStartTimestamp=@1700000000\n")
            for name, text in (("systemctl", show), ("journalctl", journal + "\n"), ("claude", json.dumps(auth))):
                (d / f"{name}.txt").write_text(text)
                f = d / name
                f.write_text(f'#!/bin/sh\ncat "{d}/{name}.txt"\n')
                f.chmod(f.stat().st_mode | stat.S_IXUSR)
            (d / "proc/42").mkdir(parents=True)
            (d / "proc/42/environ").write_bytes(environ)
            env = dict(os.environ, SYSTEMCTL=str(d / "systemctl"), JOURNALCTL=str(d / "journalctl"),
                       CLAUDE_BIN=str(d / "claude"), PROC_ROOT=str(d / "proc"))
            r = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
            self.assertNotIn("owner@", r.stdout + r.stderr)
            return r.returncode, json.loads(r.stdout)

    def test_healthy(self):
        rc, s = self.run_it()
        self.assertEqual((rc, s["healthy"], s["restarts"], s["last_restart"]), (0, True, 3, "2023-11-14T22:13:20Z"))

    def test_process_up_but_folder_still_claimed(self):
        rc, s = self.run_it(journal="Error: This folder is already served by a terminal")
        self.assertEqual((rc, s["running"], s["process_up"]), (1, False, True))
        self.assertIn("already served", s["error"])

    def test_still_starting(self):
        self.assertEqual(self.run_it(journal="")[0], 1)

    def test_stopped(self):
        rc, s = self.run_it(active="inactive", sub="dead")
        self.assertEqual((rc, s["running"], s["last_restart"]), (1, False, None))

    def test_api_key_login_is_not_a_plan_login(self):
        rc, s = self.run_it(auth={"loggedIn": True, "authMethod": "api_key"})
        self.assertEqual((rc, s["logged_in"]), (1, False))

    def test_api_key_in_the_process_is_unhealthy(self):
        rc, s = self.run_it(environ=b"ANTHROPIC_API_KEY=x\0")
        self.assertEqual((rc, s["api_key_in_env"]), (1, True))


if __name__ == "__main__":
    unittest.main()
