"""Offline tests for the one-time copy, the start script and the job registration (spec 26)."""
import importlib.util
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import tempfile
import unittest

SEED = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("seed_data", SEED / "seed_data.py")
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


class Seed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src, self.dst = pathlib.Path(tmp.name, "live"), pathlib.Path(tmp.name, "next")
        (self.src / "cron").mkdir(parents=True)
        (self.src / "skills/a").mkdir(parents=True)
        (self.src / "skills/a/SKILL.md").write_text("x")
        (self.src / "swarm").mkdir()
        (self.src / "auth.json").write_text("secret")
        self.dst.mkdir()
        self.live = sqlite3.connect(self.src / "state.db")  # stays open, as in the running pod
        self.addCleanup(self.live.close)
        self.live.executescript("""PRAGMA journal_mode=WAL; CREATE TABLE sessions(id); CREATE TABLE messages(id);
            CREATE TABLE gateway_routing(x); CREATE TABLE session_admissions(id, status);
            INSERT INTO sessions VALUES ('s'); INSERT INTO messages VALUES (1),(2); INSERT INTO gateway_routing VALUES (1);
            INSERT INTO session_admissions VALUES ('a','terminal'),('b','started'),('c','queued');""")
        board = sqlite3.connect(self.src / "kanban.db")
        board.executescript("CREATE TABLE tasks(id, status); INSERT INTO tasks VALUES (1,'done'),(2,'ready'),(3,'running');")
        board.close()
        (self.src / "cron/jobs.json").write_text(json.dumps({"jobs": [
            {"id": "1", "name": "on", "enabled": True, "state": "scheduled", "next_run_at": "2027-01-02"},
            {"id": "2", "name": "off", "enabled": False, "state": "paused", "paused_reason": "mine"}]}))
        seed.SRC, seed.DST = str(self.src), str(self.dst)

    def rows(self, db, sql):
        con = sqlite3.connect(self.dst / db)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def test_copy_is_complete_and_cannot_repeat_work(self):
        self.assertEqual(seed.main(), 0)
        self.assertEqual(self.rows("state.db", "SELECT count(*) FROM messages"), [(2,)])  # still in the write-ahead log of the source
        self.assertEqual(self.rows("state.db", "SELECT id FROM session_admissions"), [("a",)])
        self.assertEqual(self.rows("state.db", "SELECT * FROM gateway_routing"), [])
        self.assertEqual(self.rows("kanban.db", "SELECT status FROM tasks ORDER BY id"), [("done",), ("blocked",), ("blocked",)])
        jobs = json.loads((self.dst / "cron/jobs.json").read_text())["jobs"]
        self.assertEqual([(j["enabled"], j["state"], j["next_run_at"]) for j in jobs], [(False, "paused", None)] * 2)
        self.assertEqual(jobs[1]["paused_reason"], "mine")
        self.assertTrue((self.dst / "skills/a/SKILL.md").exists())
        self.assertFalse((self.dst / "swarm").exists() or (self.dst / "auth.json").exists())

    def test_source_is_untouched_and_second_run_changes_nothing(self):
        seed.main()
        self.assertEqual(self.live.execute("SELECT count(*) FROM session_admissions").fetchone(), (3,))
        self.assertTrue(json.loads((self.src / "cron/jobs.json").read_text())["jobs"][0]["enabled"])
        (self.dst / "skills/a/SKILL.md").write_text("changed by hermes-next")
        self.assertEqual(seed.main(), 0)
        self.assertEqual((self.dst / "skills/a/SKILL.md").read_text(), "changed by hermes-next")

    def test_damaged_database_leaves_no_marker(self):
        (self.src / "kanban.db").write_bytes(b"not a database" * 400)
        with self.assertRaises(sqlite3.DatabaseError):
            seed.main()
        self.assertFalse((self.dst / seed.MARKER).exists())

    def test_missing_source_refused(self):
        seed.SRC = str(self.src / "nothing")
        self.assertEqual(seed.main(), 1)


class Start(unittest.TestCase):
    def start(self, **env):
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run(["sh", str(SEED / "start.sh")], capture_output=True, text=True,
                                  env={"PATH": os.environ["PATH"], "HERMES_GATEWAY_CMD": "env", "NOTE": tmp + "/note", **env})
            self.note = pathlib.Path(tmp, "note").read_text().strip()
        return done.stdout

    def test_off_without_secret_or_with_a_bad_id(self):
        self.assertIn("telegram: off", self.start())
        keys = {re.search(r"^API_SERVER_KEY=([0-9a-f]{64})$", self.start(API_SERVER_KEY="known"), re.M)[1] for _ in range(2)}
        self.assertEqual(len(keys), 2)  # made up on every start: a key from outside never opens the private instance
        self.assertEqual(self.note, "none")
        for bad in ("", "0", "@name", "1,2", "12 34", "-5", "*"):
            out = self.start(TELEGRAM_BOT_TOKEN="tok", TELEGRAM_OWNER_ID=bad, GATEWAY_ALLOW_ALL_USERS="true")
            self.assertIn("telegram: off", out, bad)
            for name in ("TELEGRAM_BOT_TOKEN=", "TELEGRAM_ALLOWED_USERS=", "ALLOW_ALL_USERS="):
                self.assertNotIn(name, out, bad)

    def test_on_with_one_id(self):
        out = self.start(TELEGRAM_BOT_TOKEN="tok", TELEGRAM_OWNER_ID="4242", TELEGRAM_CHANGED="20270102T000000")
        self.assertIn("telegram: on", out)
        self.assertEqual(self.note, "20270102T000000")
        self.assertIn("TELEGRAM_ALLOWED_USERS=4242\n", out)


class Jobs(unittest.TestCase):
    def test_every_job_is_registered_paused(self):
        text = (SEED / "register_jobs.sh").read_text()
        self.assertEqual(text.count("hermes cron create"), 1)
        self.assertIn("--paused ", text)


if __name__ == "__main__":
    unittest.main()
