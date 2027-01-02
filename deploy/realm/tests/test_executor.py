"""The realm executor without the swarm (spec 28 step 2): it starts, reports, and has no task to start. Offline."""
import importlib.util
import json
import pathlib
import tempfile
import time
import unittest

HERMES = pathlib.Path(__file__).resolve().parents[3] / "deploy" / "hermes"
spec = importlib.util.spec_from_file_location("executor", HERMES / "jobs" / "realm" / "executor.py")
executor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(executor)
REPO = "acme/widgets"


class Child:
    pid = 1

    def poll(self):
        return None


class WithoutTheSwarm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        (self.root / "spool" / "commands").mkdir(parents=True)
        self.started = []
        cfg = executor.config({"spool": str(self.root / "spool"), "state": str(self.root / "state"), "jobs": str(HERMES / "jobs"),
                               "swarm_repos": [REPO], "maint_repos": [REPO]})
        self.ex = executor.Executor(cfg, popen=lambda argv, **kw: self.started.append(argv) or Child(), pids=lambda: [])

    def read(self, *parts):
        return json.loads(self.root.joinpath("spool", *parts).read_text())

    def send(self, verb, **more):
        cid = "cmd-" + verb.ljust(8, "x")
        doc = dict({"id": cid, "verb": verb, "repo": REPO, "ts": time.time(), "confirm": True}, **more)
        (self.root / "spool" / "commands" / (cid + ".json")).write_text(json.dumps(doc))
        self.ex.tick()
        return self.read("results", cid + ".json")

    def test_it_reports_a_heartbeat_and_an_empty_catalog(self):
        self.ex.tick()
        self.assertLess(abs(self.read("heartbeat.json")["ts"] - time.time()), 10)
        catalog = self.read("catalog.json")
        self.assertEqual(catalog["tasks"], [])
        self.assertEqual(catalog["maint_modes"]["dsm0014/dsm-shai"], "observe")

    def test_no_task_can_be_planned_or_started(self):
        for verb in ("plan", "run"):
            self.assertEqual(self.send(verb, task="swarm-example")["state"], "refused")
        self.assertEqual(self.started, [])

    def test_a_maintainer_pass_still_starts(self):
        self.assertEqual(self.send("maint-run")["state"], "running")
        self.assertIn("/opt/jobs/repo-maintainer/run.sh", self.started[0])


if __name__ == "__main__":
    unittest.main()
