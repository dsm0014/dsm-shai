"""Offline tests for the host's side of the emergency commands (spec 26): the runner's checks and the scripts it may run."""
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runner", SCRIPTS / "hermes-control-runner.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
ID = "0123456789abcdef" * 2


def line(**doc):
    return json.dumps(doc) + "\n"


class Parse(unittest.TestCase):
    def test_accepts_the_six_words_only(self):
        for word in runner.WORDS:
            self.assertEqual(runner.parse_request(line(id=ID, word=word)), (ID, word))
        for bad in ("", "x", "[]", "null", line(id=ID), line(id=ID, word="reboot"), line(id=ID, word="../fix"), line(id=ID, word=["fix"]),
                    line(id=ID, word="fix", args="x"), line(id="../../x", word="fix"), line(id=1, word="fix"), line(id=ID, word="fix" + " " * 300)):
            self.assertIsNone(runner.parse_request(bad), bad)


class Limits(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runner.STATE, runner.SCRIPTS, runner.NOTIFY = tmp.name, tmp.name, "/nonexistent"
        pathlib.Path(tmp.name, "undo.sh").write_text("echo ran\n")
        pathlib.Path(tmp.name, "fix.sh").write_text("sleep 1; echo fixed\n")
        self.sent, self.now = [], 0
        self.r = runner.Runner(lambda i, text: self.sent.append(text), clock=lambda: self.now)

    def ask(self, number, word):
        thread = self.r.handle(line(id="%032x" % number, word=word))
        return thread

    def test_rate_limit_and_recovery(self):
        for n in range(3):
            thread = self.ask(n, "undo")
            if thread:
                thread.join()
        self.assertEqual(self.sent[:2], ["ran", "ran"])
        self.assertIn("Refused", self.sent[2])
        self.now = 3601
        self.ask(9, "undo").join()
        self.assertEqual(self.sent[-1], "ran")

    def test_repeated_id_runs_once(self):
        self.ask(1, "undo").join()
        self.assertIsNone(self.ask(1, "undo"))
        self.assertEqual(self.sent, ["ran"])

    def test_one_action_at_a_time(self):
        first = self.ask(1, "fix")
        while not self.r.acting.locked():
            pass
        self.ask(2, "undo").join()
        first.join()
        self.assertEqual([t[:7] for t in self.sent], ["Another", "fixed"])


class ControlScripts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        (self.tmp / "bin").mkdir()
        (self.tmp / "s/control").mkdir(parents=True)
        for f in (SCRIPTS / "control").glob("*.sh"):
            (self.tmp / "s/control" / f.name).write_bytes(f.read_bytes())

    def fake(self, name, body):
        path = self.tmp / "bin" / name
        path.write_text("#!/bin/bash\necho \"%s $*\" >> %s/calls\n%s\n" % (name, self.tmp, body))
        path.chmod(0o755)

    def run_script(self, name):
        done = subprocess.run(["bash", str(self.tmp / "s/control" / name)], capture_output=True, text=True,
                              env={"PATH": "%s/bin:/usr/bin:/bin" % self.tmp, "HOME": str(self.tmp)})
        return done.returncode, done.stdout

    def calls(self):
        path = self.tmp / "calls"
        return path.read_text() if path.exists() else ""

    def test_stubs_say_not_available_until_the_script_exists(self):
        for name, target, args in (("fix.sh", "heal.sh", "--now"), ("pause.sh", "pause-all.sh", ""), ("gpu-off.sh", "gpu.sh", "off"), ("gpu-on.sh", "gpu.sh", "on")):
            (self.tmp / "s" / target).unlink(missing_ok=True)
            code, out = self.run_script(name)
            self.assertEqual(code, 3, name)
            self.assertIn("not available yet", out)
            (self.tmp / "s" / target).write_text('echo "got:$*"\n')
            self.assertEqual(self.run_script(name), (0, "got:%s\n" % args))

    def test_status_survives_a_dead_cluster(self):
        self.fake("kubectl", "exit 1")
        self.fake("nvidia-smi", "exit 1")
        code, out = self.run_script("status.sh")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("unknown"), 5)

    def undo(self, gh):
        self.fake("kubectl", "echo main@sha1:%s" % ("a" * 40))
        self.fake("gh", gh)
        return self.run_script("undo.sh")

    def test_undo_opens_a_revert_and_never_merges(self):
        code, out = self.undo('case "$1 $2" in "api "*) echo 381;; "pr list") ;; "pr revert") echo https://github.com/dsm0014/dsm-shai/pull/400;; esac')
        self.assertEqual(code, 0)
        self.assertIn("/pull/400", out)
        self.assertIn("gh pr revert 381 ", self.calls())
        self.assertNotIn("merge ", self.calls())

    def test_undo_twice_gives_the_open_one(self):
        code, out = self.undo('case "$1 $2" in "api "*) echo 381;; "pr list") echo https://github.com/dsm0014/dsm-shai/pull/400;; *) exit 9;; esac')
        self.assertEqual(code, 0)
        self.assertIn("Already open", out)
        self.assertNotIn("pr revert", self.calls())

    def test_undo_failures_say_nothing_was_done(self):
        for gh in ("exit 1", 'case "$1 $2" in "api "*) echo 381;; *) exit 1;; esac'):
            code, out = self.undo(gh)
            self.assertEqual(code, 1)
            self.assertIn("Nothing was done", out)
        self.fake("kubectl", "exit 1")
        self.assertEqual(self.run_script("undo.sh")[0], 1)


class Gate(unittest.TestCase):
    NOW = 1_800_000_000

    def gate(self, days, **change):
        with tempfile.TemporaryDirectory() as tmp:
            rows, runs = [], []
            for n in days:
                run, at = "run_%032x" % n, self.NOW - n * 86400 - 3600
                runs.append(run)
                rows += [dict(at=at, event="started", run=run, test=change.get("test", False)), dict(at=at, event="ended", run=run, status="completed")]
                if n != change.get("unfetched"):
                    rows.append(dict(at=at, event="fetched", run=run))
            pathlib.Path(tmp, "l").write_text("garbage\n" + "".join(json.dumps(r) + "\n" for r in rows))
            pathlib.Path(tmp, "u").write_text(change.get("usage") or json.dumps({"runs": [] if change.get("invented") else runs, "telegram_days": []}))
            done = subprocess.run(["bash", str(SCRIPTS / "hermes-next-gate.sh")], capture_output=True, text=True,
                                  env={**os.environ, "ASK_HERMES_LEDGER": tmp + "/l", "GATE_USAGE_FILE": tmp + "/u", "GATE_NOW": str(self.NOW)})
            return done.returncode, done.stdout

    def test_passes_only_with_seven_days_in_a_row(self):
        self.assertEqual(self.gate(range(7))[0], 0)
        self.assertEqual(self.gate(range(1, 8))[0], 0)
        code, out = self.gate([0, 1, 2, 4, 5, 6, 7, 8])
        self.assertEqual(code, 1)
        self.assertIn("3 of 7", out)
        self.assertEqual(self.gate([])[0], 1)

    def test_trials_invented_ids_and_lost_results_do_not_count(self):
        self.assertEqual(self.gate(range(7), test=True)[0], 1)
        self.assertEqual(self.gate(range(7), invented=True)[0], 1)
        self.assertEqual(self.gate(range(8), unfetched=3)[0], 1)
        self.assertEqual(self.gate(range(7), usage="oops")[0], 2)


if __name__ == "__main__":
    unittest.main()
