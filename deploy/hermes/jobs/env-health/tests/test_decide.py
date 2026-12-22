"""Decision logic of env-health: what counts as broken, the grouping into causes, and the plan (offline)."""
import unittest

from helpers import envhealth as eh, cond, job, pod, raw, resolve, ZTUNNEL_RESTARTED, ZTUNNEL_FRESH


def keys(r):
    return [c["key"] for c in resolve(r)]


class Healthy(unittest.TestCase):
    """Nothing here may lead to a PR."""

    def quiet(self, r):
        problems, _, unknown = eh.find_problems(r)
        self.assertEqual((problems, unknown), ([], []))
        self.assertEqual(eh.find_causes(problems, r), [])

    def test_all_healthy(self):
        self.quiet(raw())

    def test_leftover_failed_pods_are_history(self):
        self.quiet(raw(
            pods={"hermes": [pod("m-1-x", "Failed", ("Job", "m-1"))], "ollama": [pod("ollama-old", "Failed", ("ReplicaSet", "ollama-1")), pod("ollama-new")]},
            jobs={"hermes": [job("m-1", "m", failed=1, created="2026-12-22T01:00:00Z"), job("m-2", "m", succeeded=1, created="2026-12-22T02:00:00Z")]},
            cronjobs={"hermes": [{"metadata": {"name": "m"}}]}))

    def test_ztunnel_restart_alone_is_no_problem(self):
        self.quiet(raw(pods={"istio-system": [ZTUNNEL_RESTARTED]}))

    def test_running_cronjob_pod_is_no_problem(self):
        self.quiet(raw(pods={"hermes": [pod("m-3-x", "Pending", ("Job", "m-3"), waiting="ContainerCreating")]}))

    def test_extraction_watch_is_a_note(self):
        r = raw(jobs={"openviking": [job("w-1", "openviking-extraction-watch", failed=1)]},
                cronjobs={"openviking": [{"metadata": {"name": "openviking-extraction-watch"}}]})
        problems, notes, _ = eh.find_problems(r)
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)


class Broken(unittest.TestCase):
    def incident(self):
        """2026-12-22: ztunnel restarted, LiteLLM could not reach Postgres, six stages waited, and the gateway image was gone."""
        wait = "dependency 'flux-system/litellm' is not ready"
        return raw(
            http={"realm": 200, "litellm": "error: ConnectionResetError", "openviking": "error: ConnectionResetError"},
            flux=[cond("litellm", "health check failed after 15m0s"), cond("hermes", wait), cond("realm", wait)],
            maintainer_entries=[{"event": "run", "status": "failed", "ts": 1_800_000_000 - 60, "reason": "URLError"}],
            pods={"litellm": [pod("litellm-abc-1", waiting="CrashLoopBackOff", message="back-off", started="2026-12-10T01:00:00Z")],
                  "istio-system": [ZTUNNEL_RESTARTED, pod("istio-ingressgateway-1", waiting="ImagePullBackOff",
                                   message="403 Forbidden", image="registry.istio.io/release/proxyv2:1.30.8-distroless")]})

    def test_the_2026_12_22_incident_is_two_causes_not_ten(self):
        c = resolve(self.incident())
        self.assertEqual([(x["key"], x["fix"]) for x in c], [("mesh-gap", "mesh"), ("image-pull-istio-system", "haiku")])
        self.assertEqual(len(c[0]["problems"]), 7)
        self.assertIn("403 Forbidden", c[1]["problems"][0]["message"])

    def test_mesh_gap_not_blamed_with_a_fresh_ztunnel(self):
        r = self.incident()
        r["pods"]["istio-system"] = [ZTUNNEL_FRESH]
        self.assertEqual(keys(r), ["pod-litellm"])

    def test_mesh_gap_not_blamed_for_a_new_pod(self):
        r = self.incident()
        r["pods"]["litellm"] = [pod("litellm-new-1", waiting="CrashLoopBackOff", started="2026-12-23T00:00:00Z")]
        self.assertNotIn("mesh-gap", keys(r))

    def test_key_survives_a_new_pod_name(self):
        a = raw(pods={"litellm": [pod("litellm-a", waiting="CrashLoopBackOff")]})
        b = raw(pods={"litellm": [pod("litellm-b", ready=False)]})
        self.assertEqual(keys(a), keys(b))

    def test_squid(self):
        r = raw(squid="HTTP/1.1 503 Service Unavailable",
                maintainer_entries=[{"event": "run", "status": "failed", "ts": 1_800_000_000 - 60}])
        c = resolve(r)
        self.assertEqual([(x["key"], x["fix"], len(x["problems"])) for x in c], [("squid", "squid", 2)])

    def test_flux_failure_of_its_own(self):
        r = raw(flux=[cond("realm", "kustomize build failed: bad yaml"), cond("x", "dependency 'flux-system/realm' is not ready")])
        self.assertEqual(keys(r), ["flux-realm"])

    def test_failing_cronjob(self):
        r = raw(jobs={"litellm": [job("k-1", "k", succeeded=1, created="2026-12-22T01:00:00Z"), job("k-2", "k", failed=1, created="2026-12-22T02:00:00Z")]},
                cronjobs={"litellm": [{"metadata": {"name": "k"}}]})
        self.assertEqual(keys(r), ["cronjob-k"])

    def test_checks_that_cannot_run_are_unknown(self):
        problems, _, unknown = eh.find_problems(raw(flux=None, hermes_pods=None, pods={"hermes": None}))
        self.assertEqual(problems, [])
        self.assertEqual(unknown, ["flux", "hermes", "pods-hermes"])


class Parsers(unittest.TestCase):
    def test_connect_status(self):
        self.assertEqual(eh.parse_connect_status("HTTP/1.1 200 Connection established"), 200)
        self.assertIsNone(eh.parse_connect_status("error: ConnectionRefusedError"))
        self.assertIsNone(eh.parse_connect_status(""))

    def test_maintainer_status(self):
        now = 1_800_000_000
        for entries, level in (([], "unknown"), ([{"event": "run", "status": "ok", "ts": now - 60}], "ok"),
                               ([{"event": "run", "status": "failed", "ts": now - 60}], "warn"),
                               ([{"event": "run", "status": "ok", "ts": now - 3 * 3600}], "warn")):
            self.assertEqual(eh.maintainer_status(entries, now)[0], level)

    def test_repo_work_failures_window(self):
        runs = [{"kind": "repo_work", "status": "failed"}] * 4 + [{"kind": "repo_work", "status": "ok"}]
        self.assertEqual(eh.repo_work_failures(runs), (4, 5))


class Plan(unittest.TestCase):
    NOW = 1_800_000_000

    def why(self, n=1, open_keys=frozenset(), handled=None):
        return [w for _, w in eh.plan([{"key": "k%d" % i} for i in range(n)], open_keys, handled or {}, self.NOW)]

    def test_act_or_skip(self):
        self.assertEqual(self.why(), [None])
        self.assertEqual(self.why(open_keys={"k0"}), ["PR already open"])
        self.assertEqual(self.why(open_keys=None), ["open PRs unknown"])
        self.assertIn("cooldown", self.why(handled={"k0": self.NOW - 60})[0])
        self.assertEqual(self.why(handled={"k0": self.NOW - eh.COOLDOWN_SECONDS - 1}), [None])
        self.assertEqual(self.why(n=5).count(None), eh.MAX_PRS_PER_PASS)

    def test_only_causes_seen_twice(self):
        self.assertEqual(eh.confirmed([{"key": "a"}, {"key": "b"}], [{"key": "b", "x": 1}, {"key": "c"}]), [{"key": "b", "x": 1}])

    def pr(self, ref, repo=eh.REPO, title="env-health: x"):
        return {"title": title, "head": {"ref": ref, "repo": {"full_name": repo}}}

    def test_pr_key(self):
        self.assertEqual(eh.pr_key(self.pr("env-health/pods-hermes-202612100817")), "pods-hermes")
        self.assertIsNone(eh.pr_key(self.pr("env-health/pods-hermes-202612100817", repo="someone/fork")))
        self.assertIsNone(eh.pr_key(self.pr("swarm/x-202612100817")))
        self.assertIsNone(eh.pr_key(self.pr("env-health/my-own-branch")))
        self.assertIsNone(eh.pr_key(self.pr("env-health/a-202612100817", title="mine")))

    def test_stale_prs(self):
        a, b = self.pr("env-health/a-202612100817"), self.pr("env-health/b-202612100817")
        mine = self.pr("feat/env-health")
        self.assertEqual(eh.stale_prs([a, b, mine], [{"key": "a"}], []), [b])
        self.assertEqual(eh.stale_prs([a, b], [], ["flux"]), [])      # a blind pass closes nothing


if __name__ == "__main__":
    unittest.main()
