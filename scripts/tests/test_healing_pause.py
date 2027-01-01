"""Pause and resume (spec 27), offline: the code that runs inside a pod runs here for real, against a fake Hermes home, `hermes` command, API
and worker process."""
import contextlib
import http.server
import io
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from healing_fakes import deployment, pod
import checks
import common
import pause

WORKER = "dsm_fake_worker_%d.py" % os.getpid()          # a name that nothing else on this machine has
HERMES = """#!/bin/sh
case "$1" in
  pause) echo "{\\"reason\\": \\"$3\\"}" > "$HERMES_HOME/ESTOP";;
  resume) rm -f "$HERMES_HOME/ESTOP";;
esac
"""


class PauseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        for d in ("state", "bin", "hermes", "hermes-next", "hermes-tasks", "maint"):
            (self.tmp / d).mkdir()
        (self.tmp / "bin/hermes").write_text(HERMES)
        (self.tmp / "bin/hermes").chmod(0o755)
        for home in ("hermes", "hermes-tasks"):
            with contextlib.closing(sqlite3.connect(self.tmp / home / "state.db")) as db, db:
                db.execute("CREATE TABLE session_admissions (request_id TEXT, status TEXT)")
                db.execute("INSERT INTO session_admissions VALUES ('run_old', 'terminal')")
        (self.tmp / "hermes-next/state.db").write_text("private: opening this would fail the test")
        old = (common.STATE, pause.run, checks.kube, pause.WORKERS)
        self.addCleanup(lambda: (setattr(common, "STATE", old[0]), setattr(pause, "run", old[1]), setattr(checks, "kube", old[2]), setattr(pause, "WORKERS", old[3])))
        common.STATE, pause.run, pause.WORKERS = str(self.tmp / "state"), self.fake_exec, [WORKER]
        self.down = set()
        self.items = [x for n in pause.INSTANCES for x in (deployment(n), pod(n + "-abc-1", owner=("ReplicaSet", n + "-abc")))]
        checks.kube = lambda *a, **k: {"items": self.items}
        outer, self.stops = self, []

        class Api(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                outer.stops.append((self.path, self.headers["Authorization"]))
                with contextlib.closing(sqlite3.connect(outer.tmp / "hermes-tasks/state.db")) as db, db:
                    db.execute("UPDATE session_admissions SET status='terminal' WHERE request_id=?", (self.path.split("/")[3],))
                self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        self.api = "http://127.0.0.1:%d" % srv.server_port

    def fake_exec(self, args, timeout, script):
        name = args[args.index("-i") + 1].removesuffix("-abc-1")
        if name in self.down:
            return 1, "", "no pod"
        env = {"PATH": "%s:%s" % (self.tmp / "bin", os.environ["PATH"]), "HERMES_HOME": str(self.tmp / name), "API_SERVER_KEY": "k", "KUBERNETES_SERVICE_HOST": "x"}
        script = script.replace('ORDER.get("api", "http://127.0.0.1:8642")', repr(self.api))
        done = subprocess.run([sys.executable, "-I", "-"], input=script, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return 0, done.stdout, ""

    def call(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pause.main(["pause.py", *argv])
        return code, out.getvalue()

    def stopped(self):
        return [n for n in pause.INSTANCES if (self.tmp / n / "ESTOP").exists()]

    def test_pause_then_resume_restores_what_was_there(self):
        (self.tmp / "hermes/ESTOP").write_text("the owner's own reason")
        code, text = self.call()
        self.assertEqual((code, self.stopped()), (0, list(pause.INSTANCES)), text)
        self.assertIn("--resume", text)
        self.assertEqual(self.call()[0], 0)                                     # a second pause must not forget what was there
        self.assertTrue(common.read_json("paused.json", None))
        code, text = self.call("--resume")
        self.assertEqual((code, self.stopped()), (0, ["hermes"]), text)
        self.assertEqual((self.tmp / "hermes/ESTOP").read_text(), "the owner's own reason")
        self.assertIsNone(common.read_json("paused.json", None))
        self.assertIn("not paused", self.call("--resume")[1])

    def test_running_tasks_and_workers_end(self):
        with contextlib.closing(sqlite3.connect(self.tmp / "hermes-tasks/state.db")) as db, db:
            db.executemany("INSERT INTO session_admissions VALUES (?, 'started')", [("run_a",), ("run_b",)])
        (self.tmp / WORKER).write_text("import time; time.sleep(60)")
        worker = subprocess.Popen([sys.executable, str(self.tmp / WORKER)])
        self.addCleanup(worker.kill)
        time.sleep(0.3)
        threading.Thread(target=worker.wait, daemon=True).start()               # reap it, as a container does
        code, text = self.call()
        self.assertEqual(code, 0, text)
        self.assertEqual(sorted(self.stops), [("/v1/runs/run_a/stop", "Bearer k"), ("/v1/runs/run_b/stop", "Bearer k")])
        self.assertIn("stopped 2 running task(s)", text)
        self.assertIsNotNone(worker.poll())

    def test_a_stop_set_by_somebody_else_in_between_stays(self):
        self.call()
        (self.tmp / "hermes/ESTOP").write_text("stopped by hand later")
        self.assertEqual(self.call("--resume")[0], 0)
        self.assertEqual(self.stopped(), ["hermes"])

    def test_unreachable_parts_are_said_and_finished_later(self):
        self.down = {"hermes"}
        code, text = self.call()
        self.assertEqual(code, 1)
        self.assertIn("hermes could not be reached and was NOT paused", text)
        self.down = {"hermes-tasks"}
        self.assertEqual(self.call("--resume")[0], 1)
        self.assertEqual(list(common.read_json("paused.json", None)["parts"]), ["hermes-tasks"])
        self.down = set()
        self.assertEqual((self.call("--resume")[0], self.stopped()), (0, []))

    def test_cluster_down(self):
        checks.kube = lambda *a, **k: None
        code, text = self.call()
        self.assertEqual(code, 1)
        self.assertIn("NOT paused", text)
        self.assertTrue(common.read_json("paused.json", None))                  # the work on this PC is off all the same

    def test_automated_claude_runs_end(self):
        run = subprocess.Popen(["sleep", "60"], start_new_session=True)
        other = subprocess.Popen(["sleep", "60"], start_new_session=True)
        self.addCleanup(run.kill); self.addCleanup(other.kill)
        common.write_json("claude-running.json", {"a": {"pid": run.pid, "start": pause.start_ticks(run.pid)}, "b": {"pid": other.pid, "start": "1"}})
        self.assertIn("ended 1", self.call()[1])
        self.assertIsNotNone(run.wait(5))
        self.assertIsNone(other.poll())                                         # same number, another process


if __name__ == "__main__":
    unittest.main()
