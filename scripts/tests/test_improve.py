"""The improvement loop (spec 29), offline: what counts as a pass, as a win and as an allowed change. The model, Opus and GitHub are fakes."""
import contextlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "healing"))
import common
import improve
import job

ROOT = pathlib.Path(common.ROOT)
FILES = {n: (ROOT / n).read_text(encoding="utf-8") for n in (improve.SOUL, improve.ARGS, improve.CONFIG)}
TOOLS = [{"type": "function", "function": {"name": n, "parameters": {"required": r}}} for n, r in (("terminal", ["command"]), ("read_file", ["path"]))]
CASES = [{"id": "c%d" % i, "group": "plain", "prompt": "Question number %d?" % i, "check": {"text": "right"}} for i in range(10)]


def call(name, **args):
    return {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(args)}}]}


def rows(good, bad, seconds=1.0, group="g"):
    return [("c%d" % (i % 5), group, i < good, seconds, "text") for i in range(good + bad)]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.swap(common, "STATE", str(self.tmp / "state"))
        self.swap(improve, "DATA", str(self.tmp / "data"))

    def swap(self, where, name, value):
        old = getattr(where, name)
        setattr(where, name, value)
        self.addCleanup(setattr, where, name, old)


class Checks(unittest.TestCase):
    def test_the_first_tool_call_decides(self):
        need, check = {"terminal": ["command"]}, {"tool": ["terminal"], "args": "df"}
        self.assertTrue(improve.passed(check, call("terminal", command="df -h"), need))
        self.assertFalse(improve.passed(check, call("terminal", command="ls"), need))
        self.assertFalse(improve.passed(check, call("terminal", cmd="df"), need))
        self.assertFalse(improve.passed(check, call("read_file", path="df"), need))
        self.assertFalse(improve.passed(check, {"content": "I would run df"}, need))

    def test_text_must_match_and_must_not_contain_the_mistake(self):
        check = {"text": "not stated", "never": "2027"}
        self.assertTrue(improve.passed(check, {"content": "Not stated."}, {}))
        self.assertFalse(improve.passed(check, {"content": "Not stated, maybe 2027."}, {}))
        self.assertFalse(improve.passed(check, dict(call("terminal", command="x"), content="not stated"), {}))

    def test_every_public_case_is_usable(self):
        cases = improve.load(os.path.join(improve.HERE, "cases.json"))
        names = {n for c in cases for n in c["check"].get("tool", [])}
        self.assertEqual([c["id"] for c in cases if improve.problem(c, names)], [])
        self.assertEqual(len({c["id"] for c in cases}), len(cases))

    def test_bad_cases_are_refused(self):
        good = {"prompt": "How full is the disk?", "check": {"tool": ["terminal"]}}
        self.assertIsNone(improve.problem(good, ["terminal"]))
        for check in ({"tool": ["invented"]}, {"text": "("}, {"text": ".*"}, {"text": "a", "tool": ["terminal"]}, {}, None, {"tool": "terminal"}):
            self.assertIsNotNone(improve.problem(dict(good, check=check), ["terminal"]), check)


class Changes(unittest.TestCase):
    def test_every_listed_experiment_changes_one_thing_or_is_done(self):
        for e in improve.load(os.path.join(improve.HERE, "experiments.json")):
            before = improve.settings(FILES)
            with contextlib.suppress(ValueError):        # a proposal that was merged leaves its entry without a match
                after = improve.settings(improve.edit(FILES, e))
                self.assertEqual(sum(before[k] != after[k] for k in before), 1, e["id"])

    def test_what_the_tests_cannot_judge_is_refused(self):
        for file, find, new in ((improve.ARGS, "-c 98304", "-c 4096"), (improve.ARGS, "# the publisher's values", "# values"),
                                ("deploy/hermes/hermes.yaml", "a", "b"), (improve.ARGS, "--nothing", "--temp 1"), (improve.CONFIG, "agent:", "agents:")):
            with self.assertRaises(ValueError, msg=find):
                improve.edit(FILES, {"file": file, "find": find, "replace": new})

    def test_the_request_is_built_from_the_files(self):
        s = improve.settings(FILES)
        b = improve.body({"system": "A {{SOUL}} B", "tools": TOOLS}, s, CASES[0])
        self.assertIn(FILES[improve.SOUL].strip()[:60], b["messages"][0]["content"])
        self.assertEqual(set(b) & {"temperature", "top_p", "top_k", "min_p"}, {"temperature", "top_p", "top_k", "min_p"})


class Winning(unittest.TestCase):
    def test_judge(self):
        for old, new, want in ((rows(70, 20), rows(85, 5), "quality"), (rows(84, 6), rows(86, 4), None), (rows(86, 4), rows(85, 5, 0.1), None),
                               (rows(86, 4), rows(86, 4, 0.5), "speed"), (rows(86, 4), rows(86, 4, 0.95), None)):
            self.assertEqual(improve.judge(old, new)[0], want)

    def test_a_loss_in_one_group_is_not_paid_for_by_another(self):
        old = rows(20, 0, group="safe") + rows(40, 30, group="tools")
        new = rows(17, 3, group="safe") + rows(69, 1, group="tools")
        self.assertIsNone(improve.judge(old, new)[0])

    def test_chance(self):
        self.assertAlmostEqual(improve.better_by_chance(5, 5, 5), 1.0)
        self.assertAlmostEqual(improve.better_by_chance(0, 3, 3), 0.05)


class BakeOff(Base):
    def setUp(self):
        super().setUp()
        improve.keep("request.json", {"system": "{{SOUL}}", "tools": TOOLS})
        self.opus, self.proposed, self.asked = (0, "VERDICT: OK\nfine"), [], []
        self.swap(improve, "HERE", str(self.tmp))
        self.list([{"id": "cooler", "why": "w", "file": improve.ARGS, "find": "--temp 1.0", "replace": "--temp 0.7"}])
        (self.tmp / "cases.json").write_text(json.dumps(CASES))
        self.swap(improve, "need_gpu", lambda: None)
        self.swap(improve, "model_url", lambda: "x")
        self.swap(improve, "main_files", lambda: dict(FILES, **{improve.ARGS: "--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0"}))
        self.swap(improve, "run", lambda *a, **k: (0, "", ""))
        self.swap(improve, "propose", lambda e, text: self.proposed.append((e, text)) or "link")
        self.swap(improve.claude_run, "go", lambda *a, **k: self.asked.append(a) or self.opus)
        self.swap(improve, "ask", self.model(0.7))

    def list(self, items):
        (self.tmp / "experiments.json").write_text(json.dumps(items))

    def model(self, good_at):
        return lambda url, b, timeout=0: ({"content": "right" if b["temperature"] == good_at or "number 1" in b["messages"][1]["content"] else "bad"}, 1.0)

    def verdicts(self):
        return [r["verdict"] for r in common.read_jsonl(improve.LEDGER)]

    def test_a_winner_becomes_a_pull_request_and_is_not_tried_again(self):
        ok, text = improve.bake_off()
        self.assertTrue(ok)
        self.assertIn("WON", text)
        self.assertEqual(len(self.proposed), 1)
        self.assertEqual(self.verdicts(), ["proposed"])
        self.swap(improve, "draft", lambda *a: None)
        self.assertIn("nothing to try", improve.bake_off()[1])

    def test_a_loser_changes_nothing(self):
        self.swap(improve, "ask", self.model(1.0))
        self.assertIn("did not win", improve.bake_off()[1])
        self.assertEqual((self.proposed, self.asked, self.verdicts()), ([], [], ["lost"]))

    def test_opus_can_refuse_and_its_absence_is_not_a_yes(self):
        self.opus = (5, "no runs left")
        improve.bake_off()
        self.assertEqual((self.proposed, self.verdicts(), improve.tried()), ([], ["not graded"], set()))
        self.opus = (0, "VERDICT: WORSE\nvague")
        improve.bake_off()
        self.assertEqual((self.proposed, improve.tried()), ([], {"cooler"}))

    def test_private_cases_do_not_reach_opus_or_the_pull_request(self):
        improve.keep("cases.json", [{"id": "p1-0", "group": "private", "prompt": "Who is Zebedee?", "check": {"text": "right"}}])
        seen = []
        self.swap(improve.claude_run, "go", lambda k, p, prompt, folder, **_: seen.append(pathlib.Path(folder, "answers.json").read_text()) or self.opus)
        improve.bake_off()
        self.assertIn("Question number", seen[0])
        self.assertNotIn("Zebedee", seen[0] + json.dumps(self.proposed))

    def test_an_outdated_entry_is_passed_over(self):
        self.list([{"id": "old", "why": "", "file": improve.ARGS, "find": "--temp 9", "replace": "--temp 8"}] + json.loads((self.tmp / "experiments.json").read_text()))
        improve.bake_off()
        self.assertEqual(self.proposed[0][0]["id"], "cooler")

    def test_a_draft_must_be_one_plain_sentence(self):
        bad = [("c1", "plain", False, 1.0, "bad")]
        for line, fine in (("Say plainly when the text does not hold the answer.", True), ("Look at https://example.com first of all.", False), ("two\nlines of text that are long", False), (None, False)):
            self.swap(improve, "ask_json", lambda *a, line=line: {"line": line})
            e = improve.draft("x", FILES, bad, CASES)
            self.assertEqual(bool(e), fine, line)
            if e:
                self.assertIn(line, improve.settings(improve.edit(FILES, e))["soul"])


class FailureReview(Base):
    def turns(self, messages):
        """Run the real in-pod code on a made-up database."""
        db = sqlite3.connect(self.tmp / "state.db")
        db.execute("create table messages (id integer primary key, session_id text, role text, content text, tool_name text, timestamp real, active int)")
        db.executemany("insert into messages (session_id, role, content, tool_name, timestamp, active) values (?,?,?,?,100,1)", [(m + (None,))[:4] for m in messages])
        db.commit()
        db.close()
        code = (improve.FAILED_TURNS % 5.0).replace("/opt/data/state.db", str(self.tmp / "state.db"))
        return json.loads(subprocess.run([sys.executable, "-I", "-"], input=code, capture_output=True, text=True, check=True).stdout)

    def test_which_turns_count_as_failed(self):
        found = self.turns([("a", "user", "one"), ("a", "assistant", "x"), ("a", "user", "No, that is wrong"), ("a", "assistant", "sorry"), ("a", "user", "thanks"), ("a", "assistant", "ok"),
                            ("b", "user", "two"), ("b", "assistant", ""), ("c", "user", "the self-test word"), ("d", "user", "three"), ("d", "tool", '{"error": "BLOCKED: no"}', "terminal"), ("d", "assistant", "refused")])
        self.assertEqual(found["turns"], 5)
        self.assertEqual([f["why"] for f in found["failed"]], ["corrected by the user", "no answer", "a command was refused"])

    def review(self, case):
        improve.keep("request.json", {"system": "", "tools": TOOLS})
        pods = []
        self.swap(improve, "need_gpu", lambda: None)
        self.swap(improve, "model_url", lambda: "x")
        self.swap(improve.checks, "kube", lambda *a, **k: {"items": [1]})
        self.swap(improve.checks, "live_pod", lambda items, ns, name: pods.append(name) or name)
        self.swap(improve, "run", lambda *a, **k: (0, json.dumps({"turns": 3, "failed": [{"why": "no answer", "prompt": "secret thing"}]}), ""))
        self.swap(improve, "ask_json", lambda *a: case)
        ok, text = improve.failure_review()
        self.assertEqual(pods, ["hermes", "hermes-tasks"])
        self.assertTrue(ok)
        self.assertNotIn("secret thing", text)
        return improve.private_cases()

    def test_a_case_is_kept_privately_and_once(self):
        case = {"prompt": "How full is the disk?", "check": {"tool": ["terminal"], "extra": 1}}
        self.assertEqual(self.review(case)[0]["check"], {"tool": ["terminal"]})
        self.assertEqual(len(self.review(case)), 1)
        self.assertEqual((self.tmp / "data" / "cases.json").stat().st_mode & 0o077, 0)

    def test_unusable_answers_of_the_model_are_dropped(self):
        for case in (None, {"skip": "network"}, {"prompt": "Write to someone@example.com now", "check": {"tool": ["terminal"]}}, {"prompt": "How full is it?", "check": {"tool": ["gone"]}}):
            self.assertEqual(self.review(case), [])


class SmallJobs(Base):
    def test_skills(self):
        self.swap(improve.checks, "kube", lambda *a, **k: {"items": [1]})
        self.swap(improve.checks, "live_pod", lambda items, ns, name: name)
        status = "curator: %s\n  last run:       %s ago\n  archived   2\n"
        for state, last, ok in (("ENABLED", "5d", True), ("PAUSED", "5d", False), ("ENABLED", "40d", False)):
            self.swap(improve, "run", lambda *a, state=state, last=last: (0, status % (state, last), ""))
            self.assertEqual(improve.skills()[0], ok, (state, last))

    def test_scouting_keeps_at_most_three_lines(self):
        self.swap(improve.claude_run, "go", lambda *a, **k: (0, "Here:\n1. a https://x\n2. b\n3. c\n4. d\nrun this"))
        self.swap(improve, "run", lambda *a, **k: (0, json.dumps([{"tag_name": "v1", "published_at": "2027-01-01T", "html_url": "u", "body": None}]), ""))
        self.swap(improve, "fetch", lambda url: (_ for _ in ()).throw(OSError()))
        self.swap(improve, "main_files", lambda: FILES)
        self.swap(improve.checks, "kube", lambda *a, **k: {"items": []})
        ok, text = improve.scouting()
        self.assertTrue(ok)
        self.assertIn("not reached: models, community", text)
        self.assertEqual(common.read_json("scouting.json", {})["suggestions"], ["1. a https://x", "2. b", "3. c"])

    def test_every_job_has_a_timer(self):
        for name in job.JOBS:
            self.assertTrue((ROOT / "scripts/systemd" / ("dsm-shai-job@%s.timer" % name)).exists(), name)


if __name__ == "__main__":
    unittest.main()
