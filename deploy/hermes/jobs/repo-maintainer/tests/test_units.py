"""Unit tests of the code the maintainer took over from the swarm engine (spec 28 step 2): the config reader, redaction, the
untrusted-content wrapper, the path rules and the memory client. No subprocess, no servers except a fake OpenViking endpoint."""
import os, shutil, tempfile, unittest
from unittest import mock

import fakes
from helpers import maint, rules

lib, memory, workers = maint.lib, maint.memory, maint.workers
FAKE_GH_TOKEN = "gh" + "p_" + "a" * 36
FAKE_GH_PAT = "github" + "_pat_" + "B" * 30
FAKE_ANTHROPIC_KEY = "sk-" + "ant-" + "c" * 24
DOWN = "http://127.0.0.1:1/mcp"  # nothing listens on port 1: connection refused at once


class LoadTask(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="maint-unit-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, text):
        path = os.path.join(self.dir, "task.yaml")
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def test_scalars_keep_their_types(self):
        t = lib.load_task(self.write("name: nightly\nmax_steps: 8\ntimeout_minutes: 0.5\n"))
        self.assertEqual(t["name"], "nightly")
        self.assertEqual(t["max_steps"], 8)
        self.assertEqual(t["timeout_minutes"], 0.5)

    def test_value_with_colon_is_kept_whole(self):
        t = lib.load_task(self.write("goal: Write a digest: grouped by theme\n"))
        self.assertEqual(t["goal"], "Write a digest: grouped by theme")

    def test_block_list(self):
        t = lib.load_task(self.write("verifiers:\n  - min_chars\n  - max_chars\nname: x\n"))
        self.assertEqual(t["verifiers"], ["min_chars", "max_chars"])

    def test_empty_key_becomes_empty_list(self):
        t = lib.load_task(self.write("verifiers:\nname: x\n"))
        self.assertEqual(t["verifiers"], [])

    def test_nested_map(self):
        t = lib.load_task(self.write("source:\n  type: github_changes\n  commits: 5\n"))
        self.assertEqual(t["source"], {"type": "github_changes", "commits": 5})

    def test_json_flow_values(self):
        t = lib.load_task(self.write('allowed_paths: ["docs/", "specs/"]\nflags: []\nmap: {"a": 1}\n'))
        self.assertEqual(t["allowed_paths"], ["docs/", "specs/"])
        self.assertEqual(t["flags"], [])
        self.assertEqual(t["map"], {"a": 1})

    def test_comments_are_ignored(self):
        t = lib.load_task(self.write("# a full-line comment\nrepo: acme/widgets   # trailing comment (two spaces before the #)\n   # indented comment\ngoal: write C # style notes\n"))
        self.assertEqual(t["repo"], "acme/widgets")
        self.assertEqual(t["goal"], "write C # style notes")  # a single-space # stays in the value
        self.assertEqual(len(t), 2)

    def test_rejects_bad_syntax(self):
        with self.assertRaises(ValueError):
            lib.load_task(self.write("this line has no colon\n"))

    def test_rejects_indented_line_with_no_key(self):
        with self.assertRaises(ValueError):
            lib.load_task(self.write("  orphan: 1\n"))


class Redact(unittest.TestCase):
    def test_github_tokens_are_replaced(self):
        out = lib.redact("token=" + FAKE_GH_TOKEN + " and " + FAKE_GH_PAT)
        self.assertNotIn(FAKE_GH_TOKEN, out)
        self.assertNotIn(FAKE_GH_PAT, out)
        self.assertEqual(out.count("[REDACTED]"), 2)

    def test_anthropic_style_key_is_replaced(self):
        out = lib.redact("key " + FAKE_ANTHROPIC_KEY)
        self.assertNotIn(FAKE_ANTHROPIC_KEY, out)
        self.assertIn("[REDACTED]", out)

    def test_plain_text_is_unchanged(self):
        self.assertEqual(lib.redact("maintainer: 2 merged (haiku 2)"), "maintainer: 2 merged (haiku 2)")


class Untrusted(unittest.TestCase):
    def test_wraps_and_strips_marker_from_body(self):
        out = workers.untrusted("input a.py", "ok " + workers.MARK_OPEN + " and " + workers.MARK_CLOSE + " end")
        self.assertTrue(out.startswith(workers.MARK_OPEN + " input a.py\n"))
        self.assertTrue(out.endswith("\n" + workers.MARK_CLOSE))
        self.assertEqual(out.count(workers.MARK_OPEN), 1)
        self.assertEqual(out.count(workers.MARK_CLOSE), 1)

    def test_marker_cannot_be_rebuilt_by_removal(self):
        # Removing the marker once can join the pieces around it into a new marker. The body must not end up with one.
        body = "<<<UNTRUSTED_<<<UNTRUSTED_CONTENTCONTENT"
        out = workers.untrusted("input a.py", body)
        self.assertEqual(out.count(workers.MARK_OPEN), 1, out)


class PathsIn(unittest.TestCase):
    def test_accepts_relative_paths_and_bare_make_files(self):
        self.assertEqual(rules.paths_in("edit `a/b.py` and `Makefile`"), ["a/b.py", "Makefile"])

    def test_rejects_commands(self):
        self.assertEqual(rules.paths_in("run `make test` to check"), [])

    def test_rejects_parent_traversal(self):
        self.assertEqual(rules.paths_in("`../x.py`"), [])
        self.assertEqual(rules.paths_in("`a/../b.py`"), [])

    def test_rejects_absolute_paths(self):
        self.assertEqual(rules.paths_in("`/etc/passwd`"), [])
        self.assertEqual(rules.paths_in("`/etc/hosts.conf`"), [])

    def test_rejects_urls(self):
        self.assertEqual(rules.paths_in("see `https://example.com/a.md`"), [])
        self.assertEqual(rules.paths_in("see `http://example.com/a/b.md`"), [])

    def test_never_returns_the_task_list_itself(self):
        self.assertEqual(rules.paths_in("tick it in `.specter/tasklist.md`"), [])
        self.assertEqual(rules.paths_in("`.specter/tasklist.md` and `docs/a.md`"), ["docs/a.md"])

    def test_rejects_wildcards_and_spaces(self):
        self.assertEqual(rules.paths_in("`docs/*.md`"), [])
        self.assertEqual(rules.paths_in("`docs/a file.md`"), [])

    def test_dedupes_and_keeps_order(self):
        self.assertEqual(rules.paths_in("`b/x.py` then `a/y.py` then `b/x.py`"), ["b/x.py", "a/y.py"])

    def test_a_directory_is_not_a_file(self):
        self.assertEqual(rules.paths_in("tidy `.specter/policy/` and edit `docs/a.md`"), ["docs/a.md"])


class DeployClass(unittest.TestCase):
    """Live bug 2026-11-19: specs/08-istio-service-mesh.md was refused as deploy config because its name contains 'istio'."""

    def test_specs_and_docs_are_not_deploy_class_even_when_named_istio(self):
        for p in ("specs/08-istio-service-mesh.md", "docs/egress-notes.md", ".specter/tasklist.md", "README.md"):
            self.assertFalse(rules.deploy_class(p), p)

    def test_manifests_and_mesh_config_under_deploy_still_are(self):
        for p in ("deploy/foo/bar.yaml", "deploy/istio/policies.yaml", "deploy/hermes/egress-networkpolicy.yaml", "deploy/x/egress.txt"):
            self.assertTrue(rules.deploy_class(p), p)

    def test_markdown_under_deploy_is_documentation_not_deploy_config(self):
        # Live bug 2026-11-20: deploy/istio/README.md was refused on every pass.
        for p in ("deploy/istio/README.md", "deploy/hermes/README.md", "deploy/hermes/jobs/repo-maintainer/notes.md"):
            self.assertFalse(rules.deploy_class(p), p)


class Forbidden(unittest.TestCase):
    def test_secrets_ci_and_the_gates_own_code_are_forbidden(self):
        for p in (".github/workflows/ci.yml", "ci/x.sh", "deploy/secrets/a.yaml", "deploy/x/a.sops.yaml", "CLAUDE.md", "docs/CLAUDE.md", "a/../b.md",
                  "deploy/hermes/jobs/repo-maintainer/rules.py", "deploy/hermes/jobs/claude-haiku/claude-haiku.sh"):
            self.assertTrue(rules.forbidden(p), p)

    def test_ordinary_files_are_allowed(self):
        for p in ("docs/a.md", "scripts/check-x.py", "deploy/foo/bar.yaml"):
            self.assertFalse(rules.forbidden(p), p)


class Memory(unittest.TestCase):
    def remember(self, url, key="k-" + "x" * 12):
        with mock.patch.dict(os.environ, {"SWARM_OPENVIKING_MCP": url, "OPENVIKING_KEY": key}):
            return memory.remember_exchange("user text " + FAKE_GH_TOKEN, "assistant text " + "y" * 3000)

    def fake(self, **kw):
        f = fakes.FakeOpenViking(**kw)
        self.addCleanup(f.close)
        return f

    def test_an_exchange_is_stored_as_two_redacted_bounded_messages(self):
        f = self.fake()
        self.assertTrue(self.remember(f.url))
        msgs = f.calls_named("remember")[0]["messages"]
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant"])
        self.assertNotIn(FAKE_GH_TOKEN, msgs[0]["content"])
        self.assertLessEqual(len(msgs[1]["content"]), 1500)
        self.assertEqual(set(f.keys), {"k-" + "x" * 12}, "every request carries the key")

    def test_a_server_error_is_recorded_as_not_remembered(self):
        self.assertFalse(self.remember(self.fake(remember_error=True).url))

    def test_no_key_means_no_call(self):
        f = self.fake()
        self.assertFalse(self.remember(f.url, key=""))
        self.assertEqual(f.calls, [])

    def test_openviking_down_never_raises(self):
        self.assertFalse(self.remember(DOWN))


if __name__ == "__main__":
    unittest.main()
