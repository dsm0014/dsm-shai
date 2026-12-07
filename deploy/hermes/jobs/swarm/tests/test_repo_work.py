"""Autonomous repo work tests (spec 14). swarm.py runs with `kind: repo_work` as a subprocess against:
- a bare git remote made from a seed repo in a temp dir (SWARM_CLONE_URL), so clone, branch, commit and push are real;
- a stub GitHub REST API (SWARM_GITHUB_API) that records every request and answers 404 to anything unexpected;
- the fake LiteLLM gateway and fake Haiku wrapper from helpers.py (the planner and workers are scripted replies).
Offline. The only push target is the local bare remote. No test ever sends a merge request: the stub records it if the
engine tries, and the assertions check that nothing did."""
import http.server, json, os, re, shutil, subprocess, tempfile, threading, unittest, urllib.parse

from helpers import ALLOWED_REPO, FAKE_GH_TOKEN, PARENT, open_env, run_swarm
import repo_work

REPO = ALLOWED_REPO
TODAY = "2026-11-18"
TASKLIST = ("# Tasks\n\n## Open work\n\n- [x] Old finished item\n"
            "- [ ] [swarm] Rewrite the intro in `docs/a.md`\n- [ ] Unmarked item for later\n")
TASK_YAML = ("name: repo-work-test\nkind: repo_work\nrepo: %s\ngoal: Work through one swarm task in this repository.\n"
             "max_steps: 6\nmax_haiku_calls: 4\ntimeout_minutes: 5\n") % REPO
GIT_ID = {"GIT_AUTHOR_NAME": "Swarm Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
          "GIT_COMMITTER_NAME": "Swarm Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}


def seed_files(tasklist=TASKLIST):
    return {"Makefile": "test:\n\t@true\n", "docs/a.md": "# Widgets\n\nOld intro, to be replaced.\n",
            "deploy/foo/bar.yaml": "replicas: 1\n", ".specter/tasklist.md": tasklist}


def fence(text):
    return "```file\n" + text.rstrip("\n") + "\n```"


def planner_for(files):
    steps = [{"id": "s%d" % n, "title": "edit " + f, "tag": "normal", "deps": [], "inputs": [f],
              "instruction": "Rewrite " + f + " as the task asks."} for n, f in enumerate(files, 1)]
    return json.dumps({"steps": steps})


def worker_reply(prompt):
    ids = re.findall(r"<<<UNTRUSTED_CONTENT input (\S+)", prompt)
    return fence("# Widgets\n\nThis content was written for %s by the swarm test worker.\n" % ", ".join(ids or ["nothing"]))


def reply_for(files, worker=worker_reply):
    def reply(prompt):
        return planner_for(files) if "planner" in prompt else worker(prompt)
    return reply


def _git_env(home):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_TERMINAL_PROMPT": "0"}
    env.update(GIT_ID)
    return env


def git(cwd, home, *args):
    p = subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True,
                       env=_git_env(home), timeout=120)
    if p.returncode:
        raise AssertionError("git %s failed: %s" % (" ".join(args), p.stderr))
    return p.stdout


def make_remote(root, name, files):
    """Seed repo on branch main, then a bare clone of it. Returns the bare remote path."""
    seed = os.path.join(root, "seed-" + name)
    os.makedirs(seed)
    git(seed, root, "init", "-q")
    git(seed, root, "symbolic-ref", "HEAD", "refs/heads/main")
    for rel, text in files.items():
        p = os.path.join(seed, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
    git(seed, root, "add", "-A")
    git(seed, root, "commit", "-q", "-m", "seed")
    remote = os.path.join(root, "remote-" + name + ".git")
    git(root, root, "clone", "-q", "--bare", seed, remote)
    return remote


class RepoStub:
    """Stub GitHub REST API for one repo. Records every request as (method, path, body)."""

    def __init__(self, tasklist):
        self.tasklist, self.open_pulls, self.closed_pulls, self.default_branch = tasklist, [], [], "main"
        self.requests = []
        self.lock = threading.Lock()
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _handle(self, method):
                n = int(self.headers.get("Content-Length", 0) or 0)
                body = self.rfile.read(n).decode() if n else ""
                with stub.lock:
                    stub.requests.append((method, self.path, body))
                u = urllib.parse.urlparse(self.path)
                code, payload, ctype = stub.answer(method, u.path, u.query)
                data = payload.encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

            def do_PUT(self):
                self._handle("PUT")

            def do_PATCH(self):
                self._handle("PATCH")

            def do_DELETE(self):
                self._handle("DELETE")

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def answer(self, method, path, query=""):
        base = "/repos/" + REPO
        js = "application/json"
        if method == "GET" and path == base:
            return 200, json.dumps({"default_branch": self.default_branch}), js
        if method == "GET" and path == base + "/pulls":
            return 200, json.dumps(self.closed_pulls if "state=closed" in query else self.open_pulls), js
        if method == "GET" and path.startswith(base + "/issues/") and path.endswith("/comments"):
            return 200, "[]", js
        if method == "GET" and path == base + "/contents/.specter/tasklist.md":
            return 200, self.tasklist, "text/plain"
        if method == "POST" and path == base + "/pulls":
            return 201, json.dumps({"number": 7, "html_url": "https://example.invalid/pr/7"}), js
        if method == "POST" and path == base + "/issues/7/labels":
            return 200, "{}", js
        return 404, json.dumps({"message": "Not Found"}), js

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class RepoWorkCase(unittest.TestCase):
    """Shared world: a bare remote with SEED files, a stub API, a task file, and the fake gateway (planner and workers)."""

    def setUp(self):
        self.env = open_env(self, delay=0.0)
        self.root = tempfile.mkdtemp(prefix="swarm-repo-work-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.work = os.path.join(self.root, "work")
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.work)
        os.makedirs(self.home)
        self.remote = make_remote(self.root, "main", seed_files())
        self.main_sha = git(self.remote, self.root, "rev-parse", "main").strip()
        self.stub = RepoStub(TASKLIST)
        self.addCleanup(self.stub.close)
        self.task = os.path.join(self.root, "task.yaml")
        with open(self.task, "w") as f:
            f.write(TASK_YAML)
        self.env.gateway.reply = reply_for(["docs/a.md"])

    def run_repo(self, *args, **over):
        env = {"SWARM_REPO_WORK": "1", "SWARM_WORK": self.work, "SWARM_CLONE_URL": self.remote,
               "SWARM_GITHUB_API": self.stub.url, "GITHUB_TOKEN": FAKE_GH_TOKEN, "SWARM_TODAY": TODAY,
               "SWARM_ORCHESTRATOR": "chat", "HOME": self.home, "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_TERMINAL_PROMPT": "0"}
        env.update(GIT_ID)
        env.update(over)
        return run_swarm(self.task, *args, **env)

    # ---- observations
    def audit(self):
        return self.env.audit()

    def last(self):
        return self.env.audit()[-1]

    def posts(self):
        return [r for r in self.stub.requests if r[0] == "POST"]

    def branches(self):
        return git(self.remote, self.root, "for-each-ref", "--format=%(refname:short)", "refs/heads/swarm/").split()

    def show(self, ref, path):
        return git(self.remote, self.root, "show", "%s:%s" % (ref, path))

    def main_now(self):
        return git(self.remote, self.root, "rev-parse", "main").strip()

    def workdirs(self):
        return os.listdir(self.work)

    # ---- assertions
    def assertNothingPushed(self):
        self.assertEqual(self.branches(), [], "a swarm branch was pushed")
        self.assertEqual(self.main_now(), self.main_sha, "main moved")
        self.assertEqual(self.posts(), [], "a pull request or label was posted")

    def assertNoWorkerCalls(self):
        self.assertEqual(self.env.gateway.chat_calls, 0)
        self.assertEqual(self.env.gateway.haiku_calls, 0)
        self.assertEqual(self.env.haiku_events()[0], 0)

    def assertNoMergeRequest(self):
        for method, path, _ in self.stub.requests:
            self.assertNotIn("merge", path, "merge request recorded: %s %s" % (method, path))
            self.assertIn(method, ("GET", "POST"), "unexpected write: %s %s" % (method, path))


class HappyPath(RepoWorkCase):
    def test_one_task_becomes_one_pull_request_and_nothing_is_merged(self):
        rc, out, err = self.run_repo("--run-id", "run-happy")
        self.assertEqual(rc, 0, out + err)
        last = self.last()
        self.assertEqual(last["status"], "ok", last)
        self.assertEqual(last["pr_url"], "https://example.invalid/pr/7")
        self.assertEqual(last["files"], ["docs/a.md"])
        self.assertEqual(last["chat_calls"], 2)  # planner and one worker
        self.assertEqual(last["haiku_calls"], 0)

        pulls = [r for r in self.posts() if r[1] == "/repos/%s/pulls" % REPO]
        self.assertEqual(len(pulls), 1)
        pr = json.loads(pulls[0][2])
        branch = pr["head"]
        self.assertRegex(branch, r"^swarm/%s-" % TODAY)
        self.assertEqual(pr["base"], "main")
        self.assertIn("Haiku calls: 0", pr["body"])
        labels = [json.loads(r[2])["labels"] for r in self.posts() if r[1].endswith("/labels")]
        self.assertEqual(labels, [["swarm"]])

        self.assertEqual(self.branches(), [branch])
        self.assertIn("written for docs/a.md by the swarm test worker", self.show(branch, "docs/a.md"))
        tasklist = self.show(branch, ".specter/tasklist.md")
        self.assertNotIn("Rewrite the intro", tasklist)  # the task is removed in the same commit
        self.assertIn("- [x] Old finished item", tasklist)
        self.assertIn("Unmarked item for later", tasklist)

        self.assertNoMergeRequest()
        self.assertEqual(self.main_now(), self.main_sha)
        self.assertEqual(self.workdirs(), [], "the work dir was not removed")
        self.assertIn("swarm_prs_opened_total 1", self.env.metrics())
        self.assertIn("https://example.invalid/pr/7", self.env.digest())

        # no token in anything the job writes or prints
        with open(os.path.join(self.env.state, "audit.jsonl")) as f:
            audit_text = f.read()
        written = out + err + audit_text + self.env.digest() + self.env.metrics() + pr["body"] + pr["title"]
        self.assertNotIn(FAKE_GH_TOKEN, written)


class DryRun(RepoWorkCase):
    def test_dry_run_prints_the_task_and_plan_and_calls_nothing(self):
        rc, out, err = self.run_repo("--dry-run", "--run-id", "run-dry")
        self.assertEqual(rc, 0, out + err)
        data = json.JSONDecoder().raw_decode(out)[0]
        self.assertEqual(data["task"]["files"], ["docs/a.md"])
        self.assertEqual(data["allowed_paths"], ["docs/a.md"])
        self.assertEqual([s["inputs"] for s in data["plan"]["steps"]], [["docs/a.md"]])
        self.assertNoWorkerCalls()
        self.assertNothingPushed()
        self.assertNoMergeRequest()
        last = self.last()
        self.assertTrue(last["dry_run"])
        self.assertEqual(last["status"], "ok")
        self.assertEqual(last["pr_url"], "")
        self.assertEqual(self.workdirs(), [])


class Guards(RepoWorkCase):
    def test_unset_repo_work_flag_refuses_before_any_request(self):
        rc, out, err = self.run_repo("--run-id", "run-off", SWARM_REPO_WORK=None)
        self.assertEqual(rc, 2, out + err)
        self.assertEqual(self.last()["status"], "refused")
        self.assertEqual(self.last()["reason"], "SWARM_REPO_WORK is not 1")
        self.assertEqual(self.stub.requests, [])
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_repo_not_in_allowlist_refuses_before_any_request(self):
        rc, out, err = self.run_repo("--run-id", "run-allow", SWARM_ALLOWED_REPOS="other/thing")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("SWARM_ALLOWED_REPOS", err)
        self.assertEqual(self.stub.requests, [])
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_open_swarm_pull_request_skips_the_run(self):
        self.stub.open_pulls = [{"number": 3, "head": {"ref": "swarm/2026-11-01-old-task"}}]
        rc, out, err = self.run_repo("--run-id", "run-open")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "skipped")
        self.assertEqual(self.last()["reason"], "skipped: pr open")
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_open_human_pull_request_does_not_block_a_swarm_run(self):
        self.stub.open_pulls = [{"number": 4, "head": {"ref": "feature/docs"}}]
        rc, out, err = self.run_repo("--run-id", "run-human")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        self.assertEqual(len([r for r in self.posts() if r[1].endswith("/pulls")]), 1)

    def test_a_pull_request_earlier_today_does_not_block_a_new_run(self):
        # The once-per-day limit was removed (owner decision 2026-11-19); only an OPEN swarm/ pull request blocks a run.
        os.makedirs(self.env.state, exist_ok=True)
        with open(os.path.join(self.env.state, "audit.jsonl"), "a") as f:
            f.write(json.dumps({"task": "repo-work-test", "kind": "repo_work", "status": "ok", "date": TODAY,
                                "pr_url": "https://example.invalid/pr/6"}) + "\n")
        rc, out, err = self.run_repo("--run-id", "run-again")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        self.assertEqual(len([r for r in self.posts() if r[1].endswith("/pulls")]), 1)

    def test_no_eligible_task_skips(self):
        for label, text in (("unmarked only", "# Tasks\n- [ ] Plain item `docs/a.md`\n"),
                            ("started only", "# Tasks\n- [~] [swarm] Started `docs/a.md`\n")):
            with self.subTest(label):
                self.stub.tasklist = text
                rc, out, err = self.run_repo("--run-id", "run-none")
                self.assertEqual(rc, 0, out + err)
                self.assertEqual(self.last()["status"], "skipped")
                self.assertEqual(self.last()["reason"], "skipped: no eligible task")
                self.assertNoWorkerCalls()
                self.assertNothingPushed()

    def test_forbidden_paths_are_refused_before_any_worker_call(self):
        for path in (".github/workflows/x.yml", "deploy/secrets/a.sops.yaml", "CLAUDE.md",
                     "deploy/hermes/jobs/swarm/swarm.py"):
            with self.subTest(path):
                self.stub.tasklist = "# Tasks\n\n- [ ] [swarm] Edit `%s` now\n" % path
                rc, out, err = self.run_repo("--run-id", "run-forbid")
                self.assertEqual(rc, 0, out + err)  # skipped, not blocking: the queue moves on (nothing else is eligible here)
                self.assertEqual(self.last()["status"], "skipped")
                self.assertEqual(self.last()["reason"], "skipped: no eligible task")
                self.assertIn("forbidden path in task", self.env.digest())
                self.assertNoWorkerCalls()
                self.assertNothingPushed()

    def test_more_than_the_file_cap_is_refused(self):
        self.stub.tasklist = "# Tasks\n\n- [ ] [swarm] Edit `a/1.md` `a/2.md` `a/3.md` `a/4.md` `a/5.md` `a/6.md` `a/7.md`\n"
        rc, out, err = self.run_repo("--run-id", "run-many")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["reason"], "skipped: no eligible task")
        self.assertIn("SWARM_MAX_FILES", self.env.digest())
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_deploy_path_without_marker_is_refused(self):
        self.stub.tasklist = "# Tasks\n\n- [ ] [swarm] Tune `deploy/foo/bar.yaml`\n"
        rc, out, err = self.run_repo("--run-id", "run-deploy-no")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["reason"], "skipped: no eligible task")
        self.assertIn("deploy-class path needs [swarm-deploy]", self.env.digest())
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_a_refused_first_task_does_not_block_the_next_one(self):
        # Live bug 2026-11-20: the first queued task was refused on every pass and the whole queue stood still for hours.
        self.stub.tasklist = ("# Tasks\n\n- [ ] [swarm] Tune `deploy/foo/bar.yaml`\n- [ ] [swarm] Edit `CLAUDE.md` now\n"
                              "- [ ] [swarm] Rewrite the intro in `docs/a.md`\n")
        rc, out, err = self.run_repo("--run-id", "run-skip-ahead")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        self.assertIn("docs/a.md", self.last()["files"])
        self.assertEqual(len([r for r in self.posts() if r[1].endswith("/pulls")]), 1)
        self.assertIn("deploy-class path needs [swarm-deploy]", self.env.digest())
        self.assertIn("forbidden path in task", self.env.digest())

    def test_deploy_path_with_marker_is_accepted_in_dry_run(self):
        self.stub.tasklist = "# Tasks\n\n- [ ] [swarm-deploy] Tune `deploy/foo/bar.yaml`\n"
        rc, out, err = self.run_repo("--dry-run", "--run-id", "run-deploy-dry")
        self.assertEqual(rc, 0, out + err)
        data = json.JSONDecoder().raw_decode(out)[0]
        self.assertTrue(data["task"]["deploy"])
        self.assertEqual(data["allowed_paths"], ["deploy/foo/bar.yaml"])
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_disabled_flag_and_hermes_pause_skip_repo_work(self):
        os.makedirs(self.env.state, exist_ok=True)
        open(os.path.join(self.env.state, "disabled"), "w").close()
        rc, out, err = self.run_repo("--run-id", "run-flag")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("skipped: swarm disabled flag", out)
        self.assertEqual(self.last()["status"], "skipped")
        os.remove(os.path.join(self.env.state, "disabled"))
        open(os.path.join(self.env.hermes_home, "ESTOP"), "w").close()
        rc, out, err = self.run_repo("--run-id", "run-estop")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["reason"], "hermes paused")
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_job_source_has_no_merge_call(self):
        with open(os.path.join(PARENT, "repo_work.py")) as f:
            src = f.read()
        for needle in ("/merge", "auto_merge", "merge_method", '"PUT"', '"PATCH"', '"DELETE"'):
            self.assertNotIn(needle, src)


class DeployLive(RepoWorkCase):
    def test_deploy_task_opens_a_pull_request_labelled_for_careful_review(self):
        tasklist = "# Tasks\n\n## Open work\n\n- [ ] [swarm-deploy] Tune `deploy/foo/bar.yaml`\n"
        self.stub.tasklist = tasklist
        self.remote = make_remote(self.root, "deploy", seed_files(tasklist))
        self.env.gateway.reply = reply_for(["deploy/foo/bar.yaml"])
        rc, out, err = self.run_repo("--run-id", "run-deploy")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        labels = [json.loads(r[2])["labels"] for r in self.posts() if r[1].endswith("/labels")]
        self.assertEqual(labels, [["swarm", "needs-careful-review"]])
        branch = self.branches()[0]
        self.assertIn("deploy/foo/bar.yaml", self.show(branch, "deploy/foo/bar.yaml"))
        self.assertNoMergeRequest()


class Verifiers(RepoWorkCase):
    def test_line_cap_fails_and_pushes_nothing(self):
        big = lambda prompt: fence("# Widgets\n" + "\n".join("line %d" % i for i in range(10)) + "\nmentions docs/a.md")
        self.env.gateway.reply = reply_for(["docs/a.md"], worker=big)
        rc, out, err = self.run_repo("--run-id", "run-cap", SWARM_MAX_LINES="1")
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.last()["status"], "failed")
        self.assertIn("over the file or line cap", self.last()["reason"])
        self.assertNothingPushed()
        self.assertNoMergeRequest()
        self.assertEqual(self.workdirs(), [])
        self.assertIn("repo-work failed", self.env.digest())

    def test_failing_tests_fail_the_run_and_push_nothing(self):
        rc, out, err = self.run_repo("--run-id", "run-tests", SWARM_TEST_CMD="false")
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.last()["status"], "failed")
        self.assertIn("tests failed", self.last()["reason"])
        self.assertNothingPushed()
        self.assertNoMergeRequest()
        self.assertEqual(self.workdirs(), [])

    def test_failing_tests_report_which_check_failed(self):
        """The reason carries the last lines of the output, so the digest says which check failed and why."""
        cmd = "echo 'scripts/check-x.py: broken link to target'; echo 'second line'; exit 2"
        rc, out, err = self.run_repo("--run-id", "run-tests-why", SWARM_TEST_CMD=cmd)
        self.assertEqual(rc, 1, out + err)
        reason = self.last()["reason"]
        self.assertIn("tests failed (exit 2)", reason)
        self.assertIn("scripts/check-x.py: broken link to target", reason)
        self.assertIn("second line", reason)
        self.assertIn("broken link to target", self.env.digest())
        self.assertNothingPushed()
        self.assertIn("repo-work failed", self.env.digest())

    def test_worker_without_a_file_block_fails_after_retries(self):
        self.env.gateway.reply = reply_for(["docs/a.md"], worker=lambda p: "I would rather not change this file.")
        rc, out, err = self.run_repo("--run-id", "run-noblock")
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.last()["status"], "failed")
        self.assertIn("failed its verifier", self.last()["reason"])
        self.assertEqual(self.env.gateway.chat_calls, 3)  # one planner call and two worker attempts
        self.assertNothingPushed()
        self.assertNoMergeRequest()

    def test_plan_naming_a_file_outside_the_task_fails_and_pushes_nothing(self):
        outside = json.dumps({"steps": [{"id": "s1", "title": "x", "tag": "normal", "deps": [], "inputs": ["README.md"],
                                         "instruction": "Edit the README."}]})
        self.env.gateway.reply = lambda p: outside if "planner" in p else worker_reply(p)
        rc, out, err = self.run_repo("--run-id", "run-outside")
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.last()["status"], "failed")
        self.assertIn("invalid plan", self.last()["reason"])
        self.assertEqual(self.env.gateway.chat_calls, 2)  # the planner gets one retry
        self.assertNothingPushed()


class FormerGap(unittest.TestCase):
    def test_worker_file_containing_a_code_fence_is_kept_whole(self):
        # Engine gap (repo_work.py FENCE and extract_block; the same pattern is in verifiers.v_file_block). The worker's
        # file block closes at the first "\n```", so a markdown file with its own code fence is truncated before the
        # diff is written. The truncated file still passes every check. Remove the expectedFailure once fixed.
        reply = "```file\n# T\n\n```bash\nmake test\n```\n\nafter the block\n```"
        body = repo_work.extract_block(reply)
        self.assertEqual(body, "# T\n\n```bash\nmake test\n```\n\nafter the block\n")


if __name__ == "__main__":
    unittest.main()


class FileSizeAndDeletionGuards(RepoWorkCase):
    """The first live run (2026-11-19) turned a 340 line README into 38 lines: the worker saw only part of the file."""

    def _big_remote(self, lines):
        files = seed_files()
        files["docs/a.md"] = "\n".join("line %d of the document" % i for i in range(lines)) + "\n"
        return make_remote(self.root, "big", files)

    def test_file_too_large_to_see_whole_is_refused_before_any_worker_call(self):
        rc, out, err = self.run_repo("--run-id", "run-big", SWARM_CLONE_URL=self._big_remote(40), SWARM_MAX_FILE_CHARS="200")
        self.assertEqual(rc, 2, out + err)
        self.assertEqual(self.last()["status"], "refused")
        self.assertIn("larger than the worker can see", self.last()["reason"])
        self.assertNoWorkerCalls()
        self.assertEqual(self.branches(), [])
        self.assertEqual(self.posts(), [])
        self.assertEqual(self.workdirs(), [])

    def test_rewrite_that_deletes_most_of_a_file_fails_and_pushes_nothing(self):
        short = lambda prompt: fence("# Short\n\nOnly a few lines, mentions docs/a.md\n")
        self.env.gateway.reply = reply_for(["docs/a.md"], worker=short)
        rc, out, err = self.run_repo("--run-id", "run-shrink", SWARM_CLONE_URL=self._big_remote(60))
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(self.last()["status"], "failed")
        self.assertIn("failed its verifier", self.last()["reason"])  # the size check is now a step verifier (retried, then escalated)
        self.assertEqual(self.branches(), [])
        self.assertEqual(self.posts(), [])


class ShrinkGuard(RepoWorkCase):
    """Second live run (2026-11-19): a 70 line document came back as 3 lines and passed the deletion guard. The new file must keep
    at least SWARM_MIN_KEEP_PCT (70) percent of the old file's size."""

    def _remote(self, lines):
        files = seed_files()
        files["docs/a.md"] = "\n".join("line %d of the document, with some text in it" % i for i in range(lines)) + "\n"
        return make_remote(self.root, "mid", files)

    def _run_with(self, worker_lines, **over):
        # the same line text as the seed file, so only the dropped lines count as deletions
        out = lambda prompt: fence("\n".join("line %d of the document, with some text in it" % i for i in range(worker_lines)) + "\nmentions docs/a.md")
        self.env.gateway.reply = reply_for(["docs/a.md"], worker=out)
        return self.run_repo("--run-id", "run-ratio", SWARM_CLONE_URL=self._remote(70), **over)

    def test_cut_down_file_is_rejected(self):
        rc, out, err = self._run_with(3)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("failed its verifier", self.last()["reason"])
        self.assertIn("returned", self.last()["steps"][0]["fails"][-1])
        self.assertEqual(self.branches(), [])
        self.assertEqual(self.posts(), [])

    def test_a_file_that_keeps_most_of_its_size_is_accepted(self):
        rc, out, err = self._run_with(66)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())


class ExtractBlock(unittest.TestCase):
    """Live bug 2026-11-19: the worker opened with ```file docs/architecture.md and the extractor latched onto a later inner fence."""

    def test_opening_fence_with_a_path_keeps_inner_fences(self):
        reply = "```file docs/a.md\n# T\n\n```bash\nmake test\n```\n\nend\n```"
        self.assertEqual(repo_work.extract_block(reply), "# T\n\n```bash\nmake test\n```\n\nend\n")

    def test_echoed_delimiter_lines_are_dropped(self):
        reply = "```file\nline one\nUNTRUSTED_CONTENT>>>\nline two\n<<<UNTRUSTED_CONTENT input docs/a.md\n```"
        self.assertEqual(repo_work.extract_block(reply), "line one\nline two\n")

    def test_plain_and_language_fences_still_work(self):
        self.assertEqual(repo_work.extract_block("```\nx\n```"), "x\n")
        self.assertEqual(repo_work.extract_block("Sure!\n```markdown\n# H\n```\nDone."), "# H\n")
        self.assertIsNone(repo_work.extract_block("no fence here"))


class DeployClass(unittest.TestCase):
    """Live bug 2026-11-19: specs/08-istio-service-mesh.md was refused as deploy config because its name contains 'istio'."""

    def test_specs_and_docs_are_not_deploy_class_even_when_named_istio(self):
        for p in ("specs/08-istio-service-mesh.md", "docs/egress-notes.md", ".specter/tasklist.md", "README.md"):
            self.assertFalse(repo_work.deploy_class(p), p)

    def test_manifests_and_mesh_config_under_deploy_still_are(self):
        for p in ("deploy/foo/bar.yaml", "deploy/istio/policies.yaml", "deploy/hermes/egress-networkpolicy.yaml", "deploy/x/egress.txt"):
            self.assertTrue(repo_work.deploy_class(p), p)

    def test_markdown_under_deploy_is_documentation_not_deploy_config(self):
        # Live bug 2026-11-20: deploy/istio/README.md was refused on every pass.
        for p in ("deploy/istio/README.md", "deploy/hermes/README.md", "deploy/hermes/jobs/swarm/notes.md"):
            self.assertFalse(repo_work.deploy_class(p), p)


class KeepsSizeVerifier(RepoWorkCase):
    """Live bug 2026-11-19: the worker returned a 5% snippet. The size check is a step verifier, so the ladder retries and escalates."""

    def test_snippet_is_retried_then_a_whole_file_is_accepted(self):
        files = seed_files()
        files["docs/a.md"] = "\n".join("line %d of the document, with some text in it" % i for i in range(70)) + "\n"
        remote = make_remote(self.root, "snip", files)
        whole = "\n".join("line %d of the document, with some text in it" % i for i in range(70)) + "\nmentions docs/a.md"
        replies = []

        def worker(prompt):
            replies.append(1)
            return fence("just a snippet, mentions docs/a.md") if len(replies) == 1 else fence(whole)
        self.env.gateway.reply = reply_for(["docs/a.md"], worker=worker)
        rc, out, err = self.run_repo("--run-id", "run-snip", SWARM_CLONE_URL=remote)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        step = self.last()["steps"][0]
        self.assertEqual(step["attempts"], 2)
        self.assertIn("returned", step["fails"][0])

class NoMakefile(RepoWorkCase):
    """A repository with no Makefile (claude-specter at first) has no test command; the job must still open its pull request
    instead of crashing with FileNotFoundError after the worker has finished."""

    def setUp(self):
        super().setUp()
        files = seed_files()
        del files["Makefile"]
        self.remote = make_remote(self.root, "nomake", files)
        self.main_sha = git(self.remote, self.root, "rev-parse", "main").strip()

    def test_a_task_completes_without_a_makefile(self):
        rc, out, err = self.run_repo("--run-id", "run-nomake")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        self.assertNotIn("FileNotFoundError", out + err)
        self.assertEqual(len(self.branches()), 1)


class HaikuAfterClosedAttempts(RepoWorkCase):
    """Local workers get the first two attempts at a task; after two closed attempts Haiku writes the file itself (route.py: a hard
    step goes to Haiku). The orchestrator is Haiku here, so the planner always uses one Haiku call; the worker step is the difference."""
    TITLE = "swarm: " + re.sub(r"\[[^\]]*\]\s*|`", "", "[swarm] Rewrite the intro in `docs/a.md`")[:70]

    def attempt(self, closed):
        self.stub.closed_pulls = [{"number": 20 + i, "title": self.TITLE, "merged_at": None, "head": {"ref": "swarm/x"}} for i in range(closed)]
        rc, out, err = self.run_repo("--run-id", "run-closed-%d" % closed, SWARM_ORCHESTRATOR="haiku")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["status"], "ok", self.last())
        return self.last()

    def test_a_first_attempt_is_local(self):
        last = self.attempt(0)
        self.assertEqual((last["chat_calls"], last["haiku_calls"]), (1, 1), "planner on Haiku, worker local")
        self.assertNotIn("Haiku is the worker", self.env.digest())

    def test_a_second_attempt_is_still_local(self):
        last = self.attempt(1)
        self.assertEqual((last["chat_calls"], last["haiku_calls"]), (1, 1), "planner on Haiku, worker local")
        self.assertNotIn("Haiku is the worker", self.env.digest())

    def test_two_closed_attempts_send_the_worker_step_to_haiku(self):
        last = self.attempt(2)
        self.assertEqual((last["chat_calls"], last["haiku_calls"]), (0, 2), last)
        self.assertIn("2 closed attempts; Haiku is the worker", self.env.digest())

    def test_a_local_only_orchestrator_never_escalates(self):
        self.stub.closed_pulls = [{"number": 20 + i, "title": self.TITLE, "merged_at": None, "head": {"ref": "swarm/x"}} for i in range(3)]
        rc, out, err = self.run_repo("--run-id", "run-local-only", SWARM_ORCHESTRATOR="chat")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.last()["haiku_calls"], 0)


class SkillTask(RepoWorkCase):
    """[swarm-skill:<name>] (spec 19): straight to Haiku with the skill text in the instruction; the engine still does everything else."""
    LINE = "- [ ] [swarm-skill:demo-skill] Rewrite the intro in `docs/a.md`"
    SKILLS = {".claude/skills/demo-skill/SKILL.md": "---\nname: demo-skill\n---\nSKILLBODY-UNIQUE keep it short\n",
              ".claude/agents/specter/demo-skill/explore.md": "AGENTPROMPT-UNIQUE look at the format\n"}

    def setUp(self):
        super().setUp()
        self.set_tasklist(TASKLIST.replace("- [ ] [swarm] Rewrite the intro in `docs/a.md`", self.LINE))
        from test_skills import make_skills_repo  # a real local git repository stands in for the skills repo on GitHub
        self.skills_remote = make_skills_repo(self.root, self.SKILLS, name="skills-src")
        self.skill_env = {"SWARM_SKILLS_REPO": "owner/skills", "SWARM_SKILLS_URL": self.skills_remote,
                          "SWARM_SKILLS_DIR": os.path.join(self.root, "skills-cache"), "SWARM_ORCHESTRATOR": "haiku"}

    def set_tasklist(self, text):
        self.stub.tasklist = text
        self.n_remotes = getattr(self, "n_remotes", 0) + 1
        self.remote = make_remote(self.root, "skill-main-%d" % self.n_remotes, seed_files(text))
        self.main_sha = git(self.remote, self.root, "rev-parse", "main").strip()

    def go(self, *args, **over):
        env = dict(self.skill_env)
        env.update(over)
        return self.run_repo(*args, **env)

    def test_goes_straight_to_haiku_and_the_prompt_carries_the_skill(self):
        rc, out, err = self.go("--run-id", "run-skill")
        self.assertEqual(rc, 0, out + err)
        last = self.last()
        self.assertEqual(last["status"], "ok", last)
        self.assertEqual((last["chat_calls"], last["haiku_calls"]), (0, 2), "the planner and the one file step, both on Haiku; the local model never ran")
        prompts = "\n".join(self.env.gateway.haiku_prompts)
        self.assertIn("SKILLBODY-UNIQUE", prompts)
        self.assertIn("AGENTPROMPT-UNIQUE", prompts)
        self.assertIn("=== SKILL INSTRUCTIONS ===", prompts)
        self.assertEqual(last["skill"], "demo-skill")
        self.assertEqual(len(last["skill_sha"]), 10)
        pulls = [json.loads(r[2]) for r in self.posts() if r[1] == "/repos/%s/pulls" % REPO]
        self.assertEqual(len(pulls), 1)
        self.assertIn("Skill: demo-skill at %s" % last["skill_sha"], pulls[0]["body"])
        self.assertIn("written for docs/a.md", self.show(pulls[0]["head"], "docs/a.md"))
        self.assertNoMergeRequest()

    def test_the_skill_text_cannot_widen_what_the_task_may_touch(self):
        self.env.gateway.reply = reply_for(["docs/a.md", "deploy/foo/bar.yaml"])
        rc, out, err = self.go("--run-id", "run-wide")
        self.assertNotEqual(self.last()["status"], "ok", "a plan with a file the task does not name is refused as for any task")
        self.assertNothingPushed()

    def test_a_local_only_orchestrator_skips_a_skill_task(self):
        rc, out, err = self.go("--run-id", "run-local", SWARM_ORCHESTRATOR="chat")
        self.assertEqual(self.last()["status"], "skipped", self.last())
        self.assertIn("skill task needs Haiku", self.env.digest())
        self.assertNoWorkerCalls()
        self.assertNothingPushed()

    def test_an_unreachable_skills_source_skips_the_task_and_the_queue_moves_on(self):
        self.set_tasklist(TASKLIST.replace("- [ ] [swarm] Rewrite the intro in `docs/a.md`", self.LINE + "\n- [ ] [swarm] Fix `docs/a.md` instead"))
        shutil.rmtree(self.skills_remote)
        rc, out, err = self.go("--run-id", "run-down")
        self.assertIn("skill demo-skill unavailable", self.env.digest())
        self.assertEqual(self.last()["status"], "ok", "the next eligible task ran")
        self.assertIsNone(self.last()["skill"])

    def test_unset_skills_repo_skips_a_named_skill_task(self):
        rc, out, err = self.go("--run-id", "run-unset", SWARM_SKILLS_REPO="")
        self.assertEqual(self.last()["status"], "skipped")
        self.assertIn("SWARM_SKILLS_REPO is not set", self.env.digest())
        self.assertNothingPushed()

    def test_an_unnamed_skill_task_needs_no_skills_repo_but_still_uses_only_haiku(self):
        self.set_tasklist(TASKLIST.replace("- [ ] [swarm] Rewrite the intro in `docs/a.md`", "- [ ] [swarm-skill] Rewrite the intro in `docs/a.md`"))
        rc, out, err = self.go("--run-id", "run-plain", SWARM_SKILLS_REPO="")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual((self.last()["chat_calls"], self.last()["haiku_calls"]), (0, 2))
        self.assertNotIn("SKILL INSTRUCTIONS", "\n".join(self.env.gateway.haiku_prompts))

    def test_a_dry_run_reads_no_skills_and_calls_no_worker(self):
        rc, out, err = self.go("--dry-run", "--run-id", "run-skill-dry", SWARM_SKILLS_URL="/nonexistent/path")
        self.assertEqual(rc, 0, out + err)
        data = json.JSONDecoder().raw_decode(out)[0]
        self.assertTrue(data["task"]["haiku_only"])
        self.assertEqual(data["task"]["skill"], "demo-skill")
        self.assertEqual({s["tag"] for s in data["plan"]["steps"]}, {"hard"})
        self.assertNoWorkerCalls()
        self.assertFalse(os.path.exists(os.path.join(self.root, "skills-cache")))

