"""Decision logic for env-health: findings, the plan, failed-job targets and the parsers (offline)."""
import unittest

from helpers import envhealth as eh

NOW = 1_800_000_000
HEALTHY_HTTP = {"realm": 200, "litellm": 200, "openviking": 200}


def pod(name, phase="Running", owner=None, labels=None, waiting=None):
    meta = {"name": name, "labels": labels or {}}
    if owner:
        meta["ownerReferences"] = [{"kind": owner[0], "name": owner[1]}]
    st = {"phase": phase}
    if waiting:
        st["containerStatuses"] = [{"state": {"waiting": {"reason": waiting}}}]
    return {"metadata": meta, "status": st}


def job(name, cron, succeeded=0, failed=0, created="2026-12-09T00:00:00Z"):
    return {"metadata": {"name": name, "creationTimestamp": created, "ownerReferences": [{"kind": "CronJob", "name": cron}]},
            "status": {"succeeded": succeeded, "failed": failed}}


def raw(**kw):
    ready = {"metadata": {"name": "h"}, "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]}}
    base = {"now": NOW, "flux": [], "hermes_pods": [ready],
            "http": dict(HEALTHY_HTTP), "squid": "HTTP/1.1 200 Connection established",
            "maintainer_entries": [{"event": "run", "status": "ok", "ts": NOW - 600}],
            "swarm_entries": [], "pods": {ns: [] for ns in eh.NAMESPACES},
            "jobs": {ns: [] for ns in eh.NAMESPACES}, "cronjobs": {ns: [] for ns in eh.NAMESPACES}}
    base.update(kw)
    return base


def by_key(findings):
    return {f["key"]: f for f in findings}


class Parsers(unittest.TestCase):
    def test_connect_status(self):
        self.assertEqual(eh.parse_connect_status("HTTP/1.1 200 Connection established"), 200)
        self.assertEqual(eh.parse_connect_status("HTTP/1.1 503 Service Unavailable"), 503)
        self.assertIsNone(eh.parse_connect_status("error: ConnectionRefusedError"))
        self.assertIsNone(eh.parse_connect_status(""))

    def test_flux(self):
        items = [{"metadata": {"name": "a"}, "status": {"conditions": [{"type": "Ready", "status": "True"}]}},
                 {"metadata": {"name": "b"}, "status": {"conditions": [{"type": "Ready", "status": "False"}]}},
                 {"metadata": {"name": "c"}, "status": {}}]
        self.assertEqual(eh.flux_not_ready(items), ["b", "c"])

    def test_pod_problem(self):
        self.assertIsNone(eh.pod_problem(pod("p", "Running")))
        self.assertIsNone(eh.pod_problem(pod("p", "Succeeded")))
        self.assertEqual(eh.pod_problem(pod("p", "Failed")), "Error")
        self.assertEqual(eh.pod_problem(pod("p", "Running", waiting="CrashLoopBackOff")), "CrashLoopBackOff")
        self.assertEqual(eh.pod_problem(pod("p", "Pending")), "Pending")

    def test_hermes_ready(self):
        ready = {"status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}]}}
        notready = {"status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "False"}]}}
        self.assertTrue(eh.hermes_ready([notready, ready]))
        self.assertFalse(eh.hermes_ready([notready]))
        self.assertFalse(eh.hermes_ready([]))

    def test_maintainer_status(self):
        self.assertEqual(eh.maintainer_status([], NOW)[0], "unknown")
        self.assertEqual(eh.maintainer_status([{"event": "run", "status": "ok", "ts": NOW - 60}], NOW)[0], "ok")
        self.assertEqual(eh.maintainer_status([{"event": "run", "status": "failed", "ts": NOW - 60, "reason": "x"}], NOW)[0], "warn")
        self.assertEqual(eh.maintainer_status([{"event": "run", "status": "ok", "ts": NOW - 3 * 3600}], NOW)[0], "warn")
        self.assertEqual(eh.maintainer_status([{"event": "pass", "status": "ok", "ts": NOW}], NOW)[0], "unknown")

    def test_repo_work_failures_window(self):
        runs = [{"kind": "repo_work", "status": "failed"}] * 4 + [{"kind": "repo_work", "status": "ok"}]
        self.assertEqual(eh.repo_work_failures(runs), (4, 5))
        self.assertEqual(eh.repo_work_failures([{"kind": "other", "status": "failed"}]), (0, 0))


class FailedJobs(unittest.TestCase):
    def test_old_failed_pods_of_cronjob_with_succeeded_latest_run(self):
        jobs = [job("c-1", "c", failed=1, created="2026-12-09T01:00:00Z"),
                job("c-2", "c", failed=1, created="2026-12-09T02:00:00Z"),
                job("c-3", "c", succeeded=1, created="2026-12-09T03:00:00Z")]
        cron = [{"metadata": {"name": "c"}, "spec": {"failedJobsHistoryLimit": 1}}]
        pods = [pod("c-1-x", "Failed", ("Job", "c-1")), pod("c-2-x", "Failed", ("Job", "c-2")),
                pod("c-3-x", "Succeeded", ("Job", "c-3"))]
        # newest job succeeded; failed jobs newest first are c-2, c-1; history 1 keeps c-2 and deletes c-1
        self.assertEqual(eh.failed_job_targets(jobs, cron, pods), ["c-1-x"])

    def test_no_targets_when_latest_run_failed(self):
        jobs = [job("c-1", "c", failed=1, created="2026-12-09T01:00:00Z"),
                job("c-2", "c", failed=1, created="2026-12-09T02:00:00Z")]
        cron = [{"metadata": {"name": "c"}, "spec": {"failedJobsHistoryLimit": 0}}]
        pods = [pod("c-1-x", "Failed", ("Job", "c-1")), pod("c-2-x", "Failed", ("Job", "c-2"))]
        self.assertEqual(eh.failed_job_targets(jobs, cron, pods), [])

    def test_never_targets_non_job_or_non_error_pods(self):
        jobs = [job("c-1", "c", failed=1, created="2026-12-09T01:00:00Z"), job("c-2", "c", succeeded=1, created="2026-12-09T02:00:00Z")]
        cron = [{"metadata": {"name": "c"}, "spec": {"failedJobsHistoryLimit": 0}}]
        pods = [pod("c-1-x", "Failed", ("Job", "c-1")), pod("c-1-running", "Running", ("Job", "c-1")),
                pod("loose", "Failed"), pod("rs-pod", "Failed", ("ReplicaSet", "c-1"))]
        self.assertEqual(eh.failed_job_targets(jobs, cron, pods), ["c-1-x"])

    def test_deletable_guards(self):
        self.assertTrue(eh.deletable(pod("s", labels={"app.kubernetes.io/name": "squid"}), "delete-squid-pod", "egress-proxy"))
        self.assertFalse(eh.deletable(pod("s", labels={"app.kubernetes.io/name": "squid"}), "delete-squid-pod", "hermes"))
        self.assertFalse(eh.deletable(pod("h", labels={"app.kubernetes.io/name": "hermes"}), "delete-squid-pod", "egress-proxy"))
        self.assertTrue(eh.deletable(pod("j", "Failed", ("Job", "x")), "delete-failed-job-pods", "hermes"))
        self.assertFalse(eh.deletable(pod("j", "Running", ("Job", "x")), "delete-failed-job-pods", "hermes"))
        self.assertFalse(eh.deletable(pod("j", "Failed"), "delete-failed-job-pods", "hermes"))
        self.assertFalse(eh.deletable(pod("j", "Failed", ("Job", "x")), "something-else", "hermes"))


class Evaluate(unittest.TestCase):
    def test_all_healthy(self):
        f = by_key(eh.evaluate(raw()))
        self.assertEqual({v["status"] for k, v in f.items() if k != "mesh"}, {"ok"})
        self.assertEqual(f["mesh"]["status"], "unknown")

    def test_squid_failure_is_a_fix_class_with_squid_targets(self):
        sq = pod("squid-abc", labels={"app.kubernetes.io/name": "squid"})
        f = by_key(eh.evaluate(raw(squid="error: ConnectionRefusedError", pods={"egress-proxy": [sq]})))
        self.assertEqual(f["squid"]["status"], "warn")
        self.assertEqual(f["squid"]["fix"], "delete-squid-pod")
        self.assertEqual(f["squid"]["targets"], ["egress-proxy/squid-abc"])

    def test_squid_failure_without_pod_has_no_fix(self):
        f = by_key(eh.evaluate(raw(squid="HTTP/1.1 502 Bad Gateway", pods={"egress-proxy": []})))
        self.assertEqual(f["squid"]["status"], "warn")
        self.assertIsNone(f["squid"]["fix"])

    def test_unreachable_collectors_are_unknown_not_warn(self):
        f = by_key(eh.evaluate(raw(flux=None, hermes_pods=None, pods={"hermes": None})))
        self.assertEqual(f["flux"]["status"], "unknown")
        self.assertEqual(f["hermes"]["status"], "unknown")
        self.assertEqual(f["pods-hermes"]["status"], "unknown")

    def test_unhealthy_service_and_pods_with_job_fix(self):
        jobs = {"hermes": [job("c-1", "c", failed=1, created="2026-12-09T01:00:00Z"),
                           job("c-2", "c", succeeded=1, created="2026-12-09T02:00:00Z")]}
        cron = {"hermes": [{"metadata": {"name": "c"}, "spec": {"failedJobsHistoryLimit": 0}}]}
        pods = {"hermes": [pod("c-1-x", "Failed", ("Job", "c-1"))]}
        f = by_key(eh.evaluate(raw(http={"realm": 503, "litellm": 200, "openviking": 200}, pods=pods, jobs=jobs, cronjobs=cron)))
        self.assertEqual(f["realm"]["status"], "warn")
        self.assertEqual(f["pods-hermes"]["status"], "warn")
        self.assertEqual(f["pods-hermes"]["fix"], "delete-failed-job-pods")
        self.assertEqual(f["pods-hermes"]["targets"], ["hermes/c-1-x"])

    def test_repo_work_threshold(self):
        bad = [{"kind": "repo_work", "status": "failed"}] * 5
        self.assertEqual(by_key(eh.evaluate(raw(swarm_entries=bad)))["repo-work"]["status"], "warn")
        self.assertEqual(by_key(eh.evaluate(raw(swarm_entries=bad[:2])))["repo-work"]["status"], "ok")


class Plan(unittest.TestCase):
    def warn(self, key, fix=None, targets=None):
        return {"key": key, "status": "warn", "detail": "d", "fix": fix, "targets": targets or []}

    def test_one_pr_per_warning_and_fix_carried(self):
        acts = eh.plan([self.warn("squid", "delete-squid-pod", ["egress-proxy/s"]), self.warn("realm")], set(), {}, NOW)
        prs = [a for a in acts if a["kind"] == "pr"]
        self.assertEqual([a["key"] for a in prs], ["squid", "realm"])
        self.assertEqual(prs[0]["fix"], "delete-squid-pod")
        self.assertEqual(prs[0]["targets"], ["egress-proxy/s"])

    def test_no_second_pr_while_one_is_open(self):
        acts = eh.plan([self.warn("squid")], {"squid"}, {}, NOW)
        self.assertEqual(acts, [{"kind": "skip", "key": "squid", "why": "PR already open"}])

    def test_cooldown(self):
        acts = eh.plan([self.warn("squid")], set(), {"squid": NOW - 60}, NOW)
        self.assertEqual(acts[0]["kind"], "skip")
        acts = eh.plan([self.warn("squid")], set(), {"squid": NOW - eh.COOLDOWN_SECONDS - 1}, NOW)
        self.assertEqual(acts[0]["kind"], "pr")

    def test_unknown_open_prs_open_nothing(self):
        acts = eh.plan([self.warn("squid")], None, {}, NOW)
        self.assertEqual(acts[0]["kind"], "skip")

    def test_per_pass_cap(self):
        fs = [self.warn("k%d" % i) for i in range(5)]
        acts = eh.plan(fs, set(), {}, NOW)
        self.assertEqual(sum(1 for a in acts if a["kind"] == "pr"), eh.MAX_PRS_PER_PASS)

    def test_ok_and_unknown_findings_do_nothing(self):
        fs = [{"key": "a", "status": "ok", "detail": "", "fix": None, "targets": []},
              {"key": "b", "status": "unknown", "detail": "", "fix": None, "targets": []}]
        self.assertEqual(eh.plan(fs, set(), {}, NOW), [])

    def test_pr_key_and_paths(self):
        self.assertEqual(eh.pr_key("env-health: pods-hermes"), "pods-hermes")
        self.assertIsNone(eh.pr_key("swarm: x"))
        self.assertEqual(eh.finding_path("pods-hermes", "2026-12-09"), "docs/health/2026-12-09-pods-hermes.md")
        self.assertTrue(eh.path_allowed(eh.finding_path("Pods/Hermes!", "2026-12-09")))


if __name__ == "__main__":
    unittest.main()
