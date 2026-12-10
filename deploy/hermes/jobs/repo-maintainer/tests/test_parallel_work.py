"""The maintainer starts one repo-work run per repository without waiting, then waits for all of them (the CronJob pod ends
with maintain.py, so it must not exit first). A fake swarm.py stands in for the spec 14 child. Offline."""
import os, tempfile, time, unittest
from unittest import mock

from helpers import maint

FAKE = """import sys, time
time.sleep(%s)
print("noise")
print("repo-work: ok " + sys.argv[sys.argv.index("--run-id") + 1])
"""


class ParallelWork(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "swarm"))
        p = mock.patch.multiple(maint, SWARM_DIR=os.path.join(self.d, "swarm"), STATE=os.path.join(self.d, "state"))
        p.start(); self.addCleanup(p.stop)

    def fake(self, seconds):
        with open(os.path.join(self.d, "swarm", "swarm.py"), "w") as f:
            f.write(FAKE % seconds)

    def test_runs_for_two_repos_overlap_and_get_distinct_run_ids(self):
        self.fake(2)
        t0 = time.time()
        a = maint.start_repo_work({"repo": "dsm0014/dsm-realm"})
        b = maint.start_repo_work({"repo": "dsm0014/claude-specter"})
        self.assertLess(time.time() - t0, 1.5, "start_repo_work must not wait for the run")
        ra, rb = maint.finish_repo_work(a), maint.finish_repo_work(b)
        self.assertLess(time.time() - t0, 3.8, "the two runs did not overlap")
        self.assertRegex(ra, r"^repo-work: ok \d{8}T\d{6}-dsm0014-dsm-realm$")
        self.assertRegex(rb, r"^repo-work: ok \d{8}T\d{6}-dsm0014-claude-specter$")

    def test_a_run_past_its_timeout_is_killed(self):
        self.fake(30)
        with mock.patch.dict(os.environ, {"MAINT_WORK_TIMEOUT": "1"}):
            w = maint.start_repo_work({"repo": "dsm0014/dsm-shai"})
        t0 = time.time()
        self.assertEqual(maint.finish_repo_work(w), "repo-work timed out")
        self.assertLess(time.time() - t0, 5)
        self.assertIsNotNone(w["proc"].poll())


if __name__ == "__main__":
    unittest.main()
