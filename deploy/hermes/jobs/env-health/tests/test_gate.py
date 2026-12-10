"""Merge allowlist and merge gate for env-health (offline)."""
import unittest

from helpers import envhealth as eh

NOW = 1_800_000_000


def pr(**kw):
    p = {"number": 7, "title": "env-health: squid", "state": "open", "draft": False,
         "base": {"ref": "main"}, "head": {"ref": "env-health/squid-202612091200", "sha": "a" * 40}}
    p.update(kw)
    return p


def files(*names, status="added"):
    return [{"filename": n, "status": status} for n in names]


GREEN = {"total": 2, "pending": 0, "conclusions": ["success", "success"]}
CLEAR = {"no_merge": False, "merges_today": 0, "merged_this_pass": 0}


class Allowlist(unittest.TestCase):
    def test_allowed_paths(self):
        for p in ("docs/health/2026-12-09-squid.md",
                  "deploy/hermes/jobs/repo-maintainer/tests/test_gates.py",
                  "deploy/hermes/jobs/swarm/tests/helpers.py",
                  "scripts/check-yaml-tabs.sh",
                  "scripts/check-new-thing.py"):
            with self.subTest(p=p):
                self.assertTrue(eh.path_allowed(p))

    def test_refused_paths(self):
        for p in ("deploy/hermes/hermes.yaml",
                  "deploy/hermes/envhealth-cronjob.yaml",
                  "deploy/hermes/jobs/env-health/envhealth.py",       # job code, not a test
                  "deploy/hermes/jobs/swarm/tests/../swarm.py",
                  "deploy/istio/policies/policies.yaml",
                  "deploy/istio/egress/policies.yaml",
                  "deploy/secrets/hermes.enc.yaml",
                  "deploy/envhealth-rbac/rbac.yaml",
                  "clusters/dsm-shai/hermes.yaml",
                  ".github/workflows/ci.yml",
                  "ci/secret-scan.workflow.yml",
                  "scripts/check-sops.sh",                            # name contains sops (fail closed)
                  "scripts/swarm-health.sh",                          # not a check-* script
                  "docs/health/../../deploy/x.yaml",
                  "/etc/passwd",
                  "README.md",
                  ""):
            with self.subTest(p=p):
                self.assertFalse(eh.path_allowed(p))


class Gate(unittest.TestCase):
    def test_clean_docs_pr_may_merge(self):
        self.assertEqual(eh.merge_blockers(pr(), files("docs/health/2026-12-09-squid.md"), GREEN, CLEAR), [])

    def test_any_forbidden_file_blocks(self):
        why = eh.merge_blockers(pr(), files("docs/health/x.md", "deploy/hermes/hermes.yaml"), GREEN, CLEAR)
        self.assertTrue(any("deploy/hermes/hermes.yaml" in w for w in why))

    def test_deleted_or_renamed_files_block(self):
        self.assertTrue(eh.merge_blockers(pr(), files("docs/health/x.md", status="removed"), GREEN, CLEAR))
        renamed = [{"filename": "docs/health/x.md", "status": "renamed", "previous_filename": "deploy/a.yaml"}]
        self.assertTrue(eh.merge_blockers(pr(), renamed, GREEN, CLEAR))

    def test_wrong_title_branch_base_or_state_block(self):
        self.assertTrue(eh.merge_blockers(pr(title="swarm: x"), files("docs/health/x.md"), GREEN, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(head={"ref": "swarm/x", "sha": "b"}), files("docs/health/x.md"), GREEN, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(base={"ref": "dev"}), files("docs/health/x.md"), GREEN, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(draft=True), files("docs/health/x.md"), GREEN, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(state="closed"), files("docs/health/x.md"), GREEN, CLEAR))

    def test_checks_must_pass_and_exist(self):
        f = files("docs/health/x.md")
        self.assertTrue(eh.merge_blockers(pr(), f, {"total": 0, "pending": 0, "conclusions": []}, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(), f, {"total": 2, "pending": 1, "conclusions": ["success"]}, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(), f, {"total": 2, "pending": 0, "conclusions": ["success", "failure"]}, CLEAR))
        self.assertTrue(eh.merge_blockers(pr(), f, {"total": 0, "pending": 0, "conclusions": [], "error": "HTTPError"}, CLEAR))
        self.assertEqual(eh.merge_blockers(pr(), f, {"total": 2, "pending": 0, "conclusions": ["success", "skipped"]}, CLEAR), [])

    def test_caps(self):
        f = files("docs/health/x.md")
        self.assertTrue(eh.merge_blockers(pr(), f, GREEN, dict(CLEAR, merges_today=6)))
        self.assertEqual(eh.merge_blockers(pr(), f, GREEN, dict(CLEAR, merges_today=5)), [])
        self.assertTrue(eh.merge_blockers(pr(), f, GREEN, dict(CLEAR, merged_this_pass=1)))

    def test_no_merge_switch(self):
        self.assertTrue(eh.merge_blockers(pr(), files("docs/health/x.md"), GREEN, dict(CLEAR, no_merge=True)))

    def test_empty_file_list_blocks(self):
        self.assertTrue(eh.merge_blockers(pr(), [], GREEN, CLEAR))


if __name__ == "__main__":
    unittest.main()
