"""Suggested fixes: the restart annotations, the limits on Haiku's edits, and whole passes against a fake GitHub (offline)."""
import base64, contextlib, io, json, os, re, tempfile, unittest, urllib.error

from helpers import envhealth as eh, ROOT, ZTUNNEL_RESTARTED, pod, raw


def repo_file(path):
    with open(os.path.join(ROOT, path)) as f:
        return f.read()


class Stamps(unittest.TestCase):
    """Against the real manifests, so a change in their layout is noticed here and not during an outage."""

    def added(self, before, after):
        b = before.splitlines()
        return [l.strip() for l in after.splitlines() if l not in b]

    def test_istio(self):
        text = repo_file(eh.ISTIO_RELEASES)
        one = eh.stamp_release(eh.stamp_release(text, "istio-cni", "T1"), "ztunnel", "T1")
        self.assertEqual(one.count(eh.STAMP + ': "T1"'), 2)
        for name in ("istio-cni", "ztunnel"):
            doc = [d for d in one.split("\n---\n") if re.search(r"(?m)^  name: %s$" % name, d)][0]
            self.assertIn('  values:\n    podAnnotations:\n      dsm-shai/restarted-at: "T1"\n', doc)
        two = eh.stamp_release(one, "ztunnel", "T2")
        self.assertEqual((two.count('"T1"'), two.count('"T2"')), (1, 1))

    def test_squid(self):
        text = repo_file(eh.SQUID_MANIFEST)
        one = eh.stamp_workload(text, "Deployment", "squid", "T1")
        self.assertIn('  template:\n    metadata:\n      annotations:\n        dsm-shai/restarted-at: "T1"\n', one)
        self.assertEqual(self.added(text, one), ["annotations:", 'dsm-shai/restarted-at: "T1"'])
        self.assertEqual(eh.stamp_workload(one, "Deployment", "squid", "T2"), one.replace("T1", "T2"))

    def test_unknown_target_is_refused(self):
        with self.assertRaises(eh.Refused):
            eh.stamp_release(repo_file(eh.ISTIO_RELEASES), "nope", "T1")


class Edits(unittest.TestCase):
    FILES = {"deploy/x/a.yaml": "image: one\nmemory: 1Gi\nport: 1\nport2: 1\n"}

    def bad(self, old="image: one", new="image: two", path="deploy/x/a.yaml", files=None):
        with self.assertRaises(eh.Refused):
            eh.check_edits([{"path": path, "old": old, "new": new}], files or self.FILES)

    def test_good(self):
        out = eh.check_edits([{"path": "deploy/x/a.yaml", "old": "memory: 1Gi", "new": "memory: 2Gi"},
                              {"path": "deploy/x/a.yaml", "old": "image: one", "new": "image: two"}], self.FILES)
        self.assertEqual(out["deploy/x/a.yaml"], "image: two\nmemory: 2Gi\nport: 1\nport2: 1\n")

    def test_refused(self):
        self.bad(old="missing")
        self.bad(old=": 1\n")                                         # not unique
        self.bad(new="image: one")
        self.bad(path="deploy/x/other.yaml")                          # never shown to Haiku
        self.bad(new="x" * (eh.MAX_EDIT_CHARS + 1))
        self.bad(new="a: b\n---\nkind: Pod")
        for text in ("privileged: true", "kind: ClusterRoleBinding", "hostPath: {path: /}", "runAsUser: 0", "hostNetwork: true"):
            self.bad(new=text)
        for edits in (None, [], "x", [{}], [{"path": "deploy/x/a.yaml", "old": "image: one", "new": "b"}] * 9):
            with self.assertRaises(eh.Refused):
                eh.check_edits(edits, self.FILES)

    def test_paths(self):
        for p in ("deploy/litellm/litellm.yaml", "deploy/istio/helmreleases.yaml"):
            self.assertTrue(eh.path_editable(p), p)
        for p in ("deploy/secrets/a.yaml", "deploy/envhealth-rbac/rbac.yaml", "deploy/istio/policies/policies.yaml", "clusters/dsm-shai/x.yaml",
                  "deploy/hermes/egress-networkpolicy.yaml", "deploy/platform/namespaces.yaml", "deploy/../clusters/a.yaml", "scripts/a.sh",
                  ".github/workflows/a.yaml", "deploy/hermes/kustomization.yaml", "", None):
            self.assertFalse(eh.path_editable(p), p)

    def test_body_text_is_neutralised(self):
        self.assertEqual(eh.quiet("hi @bob\n[x](y) `c` <b>", 99), "hi (at)bob 'x'(y) 'c' 'b'")

    def test_answer(self):
        self.assertEqual(eh.parse_answer('ok ```json\n{"diagnosis": "d", "edits": []}\n```')["diagnosis"], "d")
        for t in ("", "no", "{}", '{"diagnosis": 1}'):
            with self.assertRaises(eh.Refused):
                eh.parse_answer(t)


class FakeGitHub:
    def __init__(self, prs=()):
        self.prs, self.calls, self.puts = list(prs), [], {}

    def __call__(self, method, path, body=None):
        self.calls.append((method, path.split("?")[0].replace("/repos/" + eh.REPO, ""), body))
        p = self.calls[-1][1]
        if method == "GET" and p == "/pulls":
            return self.prs
        if method == "GET" and p.startswith("/contents/"):
            full = os.path.join(ROOT, p[len("/contents/"):])
            if os.path.isdir(full):
                return [{"type": "file", "path": os.path.relpath(os.path.join(full, f), ROOT), "size": os.path.getsize(os.path.join(full, f))}
                        for f in sorted(os.listdir(full)) if os.path.isfile(os.path.join(full, f))]
            with open(full, "rb") as f:
                return {"content": base64.b64encode(f.read()).decode(), "sha": "s"}
        if method == "GET" and p.endswith(("/files", "/commits")):
            return [{}]
        if method == "GET":
            return {"object": {"sha": "main"}}
        if method == "PUT":
            self.puts[p[len("/contents/"):]] = base64.b64decode(body["content"]).decode()
        return {"number": 7, "html_url": "https://pr/7"}

    def did(self, method, path):
        return [b for m, p, b in self.calls if m == method and p == path]


OLD_PR = {"number": 3, "title": "env-health: pods-hermes", "head": {"ref": "env-health/pods-hermes-202612100817", "repo": {"full_name": eh.REPO}}}
GAP = dict(http={"realm": 200, "litellm": "error: ConnectionResetError", "openviking": 200}, pods={"istio-system": [ZTUNNEL_RESTARTED]})


class Pass(unittest.TestCase):
    def run_pass(self, looks, prs=(), answer=None, argv=()):
        gh, looks = FakeGitHub(prs), list(looks)
        with tempfile.TemporaryDirectory() as d:
            saved = {k: getattr(eh, k) for k in ("gh", "collect", "STATE", "HERMES_HOME", "RECHECK_SECONDS", "ask_haiku", "HAIKU")}
            try:
                eh.gh, eh.STATE, eh.HERMES_HOME, eh.RECHECK_SECONDS = gh, d + "/s", d, 0
                eh.collect = lambda now: looks.pop(0)
                eh.ask_haiku, eh.HAIKU = (lambda prompt: answer), __file__ if answer else "/nonexistent"
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(eh.run_pass(list(argv)), 0)
            finally:
                for k, v in saved.items():
                    setattr(eh, k, v)
        self.assertFalse([c for c in gh.calls if c[1].endswith("/merge")])
        return gh, out.getvalue()

    def test_healthy_opens_nothing_and_closes_old_prs(self):
        gh, _ = self.run_pass([raw()], [OLD_PR])
        self.assertEqual(gh.did("POST", "/pulls"), [])
        self.assertEqual(gh.did("PATCH", "/pulls/3"), [{"state": "closed"}])
        self.assertTrue(gh.did("DELETE", "/git/refs/heads/" + OLD_PR["head"]["ref"]))

    def test_self_healed_opens_nothing(self):
        gh, out = self.run_pass([raw(**GAP), raw()])
        self.assertEqual(gh.did("POST", "/pulls"), [])
        self.assertIn("recovered by itself", out)

    def test_broken_opens_one_pr_with_a_manifest_change(self):
        gh, _ = self.run_pass([raw(**GAP), raw(**GAP)])
        self.assertEqual(list(gh.puts), [eh.ISTIO_RELEASES])
        self.assertEqual(gh.puts[eh.ISTIO_RELEASES].count(eh.STAMP), 2)
        (pr,) = gh.did("POST", "/pulls")
        self.assertIn("What merging does", pr["body"])
        self.assertRegex(pr["head"], r"^env-health/mesh-gap-\d{12}$")

    def haiku(self, answer):
        r = lambda: raw(pods={"litellm": [pod("litellm-1", waiting="CrashLoopBackOff", message="OOMKilled")]})
        return self.run_pass([r(), r()], answer=answer)

    def test_haiku_edit_becomes_a_pr(self):
        text = repo_file("deploy/litellm/litellm.yaml")
        old = next(l for l in text.splitlines() if "memory:" in l and text.count(l) == 1)
        gh, _ = self.haiku({"diagnosis": "Out of memory.", "confidence": "high",
                            "edits": [{"path": "deploy/litellm/litellm.yaml", "old": old, "new": old + " # x"}]})
        self.assertEqual(gh.puts, {"deploy/litellm/litellm.yaml": text.replace(old, old + " # x")})
        self.assertIn("nothing has tested it", gh.did("POST", "/pulls")[0]["body"])

    def test_no_edit_means_no_pr_but_the_diagnosis_is_kept(self):
        gh, out = self.haiku({"diagnosis": "Look at the node disk.", "edits": []})
        self.assertEqual(gh.did("POST", "/pulls") + gh.did("POST", "/git/refs"), [])
        self.assertIn("Look at the node disk.", out)

    def test_haiku_off_means_no_pr(self):
        gh, out = self.haiku(None)
        self.assertEqual(gh.did("POST", "/pulls"), [])
        self.assertIn("Haiku suggestions are off", out)

    def test_dry_run_writes_nothing(self):
        gh, _ = self.run_pass([raw(**GAP)], [OLD_PR], argv=["--dry-run"])
        self.assertEqual({m for m, _, _ in gh.calls}, {"GET"})


if __name__ == "__main__":
    unittest.main()
