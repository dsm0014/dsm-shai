"""When the watchdog repairs, waits and speaks (spec 27), offline, with the four faults of the phase 5 gate on fakes."""
import contextlib
import io
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from healing_fakes import NOW, FakeRun
import checks
import common
import repairs
import watchdog

HERMES = checks.result("service:hermes/hermes", "broken", "hermes/hermes: CrashLoopBackOff", "restart hermes/hermes")
MODEL = checks.result("model", "broken", "no progress for 20 min", "unload-model")
SQUID = checks.result("squid", "broken", "the proxy does not pass traffic", "restart egress-proxy/squid")
REMOTE = checks.result("remote-control:dsm-shai", "broken", "Remote Control does not run", "restart-unit claude-remote-control@dsm-shai.service")
DISK = checks.result("disk:/", "broken", "3 GB free")


def fine(r):
    return dict(r, status="ok", fix=None)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        old = (common.STATE, common.CONF, repairs.run)
        common.STATE = common.CONF = tmp.name
        self.addCleanup(lambda: (setattr(common, "STATE", old[0]), setattr(common, "CONF", old[1]), setattr(repairs, "run", old[2])))
        self.faults, self.now, self.acts, self.said, self.delivery = {}, NOW, [], [], "sent"

    def act(self, fix, attempt):
        self.acts.append((fix, attempt))
        return True, "did " + fix

    def say(self, level, title, body):
        self.said.append((level, body))
        return self.delivery

    def go(self, *results, passes=1, **kw):
        for _ in range(passes):
            self.now += 300
            watchdog.one_pass(list(results), self.faults, self.now, **dict({"mode": "auto", "act": self.act, "say": self.say}, **kw))


class Gate(Base):
    """Each fault: seen, confirmed, repaired, reported fixed; and when the repair does not help, two attempts and one alert."""

    def test_repair_works(self):
        for fault in (HERMES, MODEL, SQUID, REMOTE):
            with self.subTest(fault["key"]):
                self.acts, self.said = [], []
                self.go(fault)
                self.assertEqual(self.acts, [])                                       # one sight is not enough
                self.go(fault)
                self.assertEqual(self.acts, [(fault["fix"], 1)])
                self.go(fine(fault))
                self.assertEqual([l for l, _ in self.said], ["info"])

    def test_repair_does_not_help(self):
        for fault in (HERMES, MODEL, SQUID, REMOTE):
            with self.subTest(fault["key"]):
                self.faults, self.acts, self.said = {}, [], []
                self.go(fault, passes=20)
                self.assertEqual(self.acts, [(fault["fix"], 1), (fault["fix"], 2)])
                self.assertEqual([l for l, _ in self.said], ["critical"])


class Rules(Base):
    def test_attempts_survive_a_recovery(self):
        for _ in range(4):
            self.go(HERMES, passes=4)
            self.go(fine(HERMES), passes=3)
        self.assertEqual(len(self.acts), 2)
        self.assertIn("critical", [l for l, _ in self.said])
        self.now += repairs.WINDOW
        self.go(HERMES, passes=2)
        self.assertEqual(len(self.acts), 3)

    def test_report_only_changes_nothing(self):
        self.go(HERMES, passes=10, mode="report")
        self.assertEqual(self.acts, [])
        self.assertEqual(len(self.said), 1)
        self.assertIn("it would restart hermes/hermes", self.said[0][1])
        self.assertEqual([r["outcome"] for r in common.read_jsonl("heal.jsonl")], ["report-only"])

    def test_mode_is_report_unless_the_line_says_auto(self):
        self.assertEqual(watchdog.mode_setting(), "report")
        (self.tmp / "healing.env").write_text("HEAL_MODE=yes\n")
        self.assertEqual(watchdog.mode_setting(), "report")
        (self.tmp / "healing.env").write_text("HEAL_MODE=auto\n")
        self.assertEqual(watchdog.mode_setting(), "auto")

    def test_no_restart_during_backup_trial_or_pause(self):
        self.go(HERMES, passes=5, hold=("backup", "the nightly backup is running"))
        self.assertEqual((self.acts, self.said, self.faults), ([], [], {}))              # services are down on purpose
        self.go(HERMES, passes=5, hold=("hold", "model-trial"))
        self.assertEqual((self.acts, len(self.said)), ([], 1))
        self.assertIn("model-trial", self.said[0][1])
        self.faults = {}
        self.go(HERMES, passes=5, paused=True)
        self.assertEqual(self.acts, [])

    def test_backup_hold_keeps_earlier_faults(self):
        self.go(HERMES)
        self.go(fine(HERMES), hold=("backup", "x"))
        self.assertEqual(self.faults[HERMES["key"]]["count"], 1)

    def test_one_cluster_repair_per_pass_and_the_root_first(self):
        self.go(HERMES, SQUID, REMOTE, passes=2)
        self.assertEqual([a for a, _ in self.acts], [SQUID["fix"], REMOTE["fix"]])

    def test_no_repair_known_speaks_once_a_day(self):
        self.go(DISK, passes=12)
        self.assertEqual(len(self.said), 1)
        self.now += 86400
        self.go(DISK)
        self.assertEqual(len(self.said), 2)

    def test_a_blind_check_neither_clears_nor_counts(self):
        blind = checks.result("pods", "unknown", "cannot list the pods")
        self.go(HERMES)
        self.go(blind, passes=3)
        self.assertEqual(self.faults[HERMES["key"]]["count"], 1)
        self.assertEqual(self.said, [])
        self.go(blind, passes=4)
        self.assertEqual(len(self.said), 1)                                             # after half an hour the blindness itself is news

    def test_cluster_down_hides_its_consequences(self):
        down = checks.result("cluster", "broken", "the cluster does not answer")
        self.go(HERMES, passes=2)
        self.go(down, passes=3)
        self.assertEqual([l for l, _ in self.said], ["critical"])

    def test_not_configured_is_silent(self):
        self.go(checks.result("telegram", "not_configured", "no bot"), passes=10)
        self.assertEqual(self.said, [])

    def test_undelivered_messages_are_sent_again(self):
        self.delivery = "failed"
        self.go(DISK, passes=3)
        self.delivery = "sent"
        self.go(DISK, passes=3)
        self.assertEqual(len(self.said), 3)                                             # two failures, one delivery
        self.faults[DISK["key"]]["told_how"] = "not configured"
        watchdog.forget_unsent(self.faults, True)
        self.go(DISK)
        self.assertEqual(len(self.said), 4)


class FixNow(Base):
    def fix(self, *results, hold=(None, "")):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = watchdog.fix_now(list(results), self.act, hold)
        return code, out.getvalue()

    def test_answers(self):
        self.assertEqual(self.fix(fine(HERMES)), (0, "Nothing is broken, so nothing was done.\n"))
        code, text = self.fix(HERMES, DISK)
        self.assertEqual((code, self.acts), (0, [(HERMES["fix"], 1)]))
        self.assertIn("No approved repair", text)
        code, text = self.fix(HERMES, hold=("backup", "the nightly backup is running"))
        self.assertEqual(len(self.acts), 1)
        for _ in range(6):
            self.fix(HERMES)
        self.assertEqual(len(self.acts), repairs.OWNER_ATTEMPTS)


class Repairs(Base):
    def test_only_approved_commands(self):
        repairs.run = FakeRun(("kubectl", ""), ("systemctl", ""), ("flux", ""), ("/api/ps", '{"models":[{"name":"m"}]}'), ("curl", ""))
        for fix in ("restart hermes/hermes", "restart-unit hermes-control.service", "flux kustomization flux-system realm", "flux source-git flux-system flux-system", "unload-model"):
            self.assertTrue(repairs.perform(fix)[0], fix)
        self.assertTrue(repairs.perform("unload-model", 2)[0])
        text = "\n".join(repairs.run.calls)
        for word in ("delete", "suspend", "scale", "patch", " apply "):
            self.assertNotIn(word, text)
        self.assertIn("flux reconcile source git flux-system", text)
        self.assertIn("rollout restart deploy/ollama", text)
        before = len(repairs.run.calls)
        for fix in ("restart litellm/postgres", "restart hermes/hermes; id", "restart-unit dsm-shai-backup.service", "restart-unit ../x.service", "flux suspend x y", "delete hermes/x", "", "flux kustomization a b --x"):
            self.assertFalse(repairs.perform(fix)[0], fix)
        self.assertEqual(len(repairs.run.calls), before)

    def test_hold(self):
        idle = [("pgrep", (1, "", "")), ("dsm-shai-backup.timer", "NextElapseUSecRealtime=@%d" % (NOW + 9000)), ("dsm-shai-backup.service", "ActiveState=inactive")]
        repairs.run = FakeRun(*idle)
        self.assertIn(repairs.hold(now=NOW)[0], (None, "soon"))                         # "soon" when the test machine has just started
        repairs.run = FakeRun(("dsm-shai-backup.service", "ActiveState=activating"))
        self.assertEqual(repairs.hold(now=NOW)[0], "backup")
        repairs.run = FakeRun(("dsm-shai-backup.timer", "NextElapseUSecRealtime=@%d" % (NOW + 200)), *idle)
        self.assertEqual(repairs.hold(now=NOW)[0], "soon")
        repairs.run = FakeRun(("pgrep -a", "12 /opt/llama-server -m /models/qwen4.gguf"), *idle)
        self.assertEqual(repairs.hold(now=NOW)[0], "hold")
        repairs.run = FakeRun(("pgrep -a", "12 /usr/lib/ollama/llama-server --model /root/.ollama/models/blobs/x"), *idle)
        self.assertNotEqual(repairs.hold(now=NOW)[0], "hold")
        repairs.run = FakeRun(("docker ps", "model-trial-llama ghcr.io/ggml-org/llama.cpp@sha256:0\n"))
        self.assertEqual(repairs.hold(now=NOW)[0], "hold")
        (self.tmp / "holds").mkdir()
        (self.tmp / "holds" / "model-trial").write_text("benchmark\n")
        os.utime(self.tmp / "holds" / "model-trial", (NOW - 60, NOW - 60))
        repairs.run = FakeRun(*idle)
        self.assertEqual(repairs.hold(now=NOW), ("hold", "model-trial: benchmark"))
        self.assertNotEqual(repairs.hold(now=NOW + 13 * 3600)[0], "hold")


class Redaction(unittest.TestCase):
    def test_secrets_do_not_pass(self):
        text = common.redact("tok" + "en=notasecret ghp_" + "a" * 36 + " 1234567890:" + "B" * 35 + " me@example.com pc.tail1234.ts.net fine")
        self.assertEqual(text.count("[removed]"), 5)
        self.assertTrue(text.endswith("fine"))


if __name__ == "__main__":
    unittest.main()
