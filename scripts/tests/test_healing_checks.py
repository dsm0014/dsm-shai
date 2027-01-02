"""What counts as broken (spec 27), offline. The pod, Flux and CronJob cases are those of env-health, which the watchdog replaced."""
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from healing_fakes import NOW, FakeRun, cronjob, deployment, flux, job, pod
import checks
import common
import mesh


def found(results):
    return [(r["key"], r["status"], r["fix"]) for r in results if r["status"] != "ok"]


class Workloads(unittest.TestCase):
    def test_healthy_cluster_with_leftovers(self):
        items = [deployment("hermes"), pod("hermes-abc-1"), pod("hermes-old-1", phase="Failed"), pod("m-1-x", phase="Failed", owner=("Job", "m-1")),
                 pod("m-3-x", phase="Pending", owner=("Job", "m-3"), waiting="ContainerCreating")]
        self.assertEqual(found(checks.check_workloads(items)), [])

    def test_dead_hermes_may_be_restarted(self):
        items = [deployment("hermes", ready=0), pod("hermes-abc-1", waiting="CrashLoopBackOff")]
        self.assertEqual(found(checks.check_workloads(items)), [("service:hermes/hermes", "broken", "restart hermes/hermes")])

    def test_key_survives_a_new_pod_name(self):
        a = checks.check_workloads([deployment("litellm", "litellm", ready=0), pod("litellm-abc-1", "litellm", waiting="CrashLoopBackOff")])
        b = checks.check_workloads([deployment("litellm", "litellm", ready=0), pod("litellm-def-2", "litellm", ready=False)])
        self.assertEqual(a[0]["key"], b[0]["key"])

    def test_no_restart_when_it_cannot_help_or_is_not_allowed(self):
        for item, ns, reason in ((deployment("hermes", ready=0), "hermes", "ImagePullBackOff"), (deployment("istiod", "istio-system", ready=0), "istio-system", "CrashLoopBackOff"),
                                 (deployment("postgres", "litellm", ready=0, kind="StatefulSet"), "litellm", "CrashLoopBackOff")):
            name = item["metadata"]["name"]
            p = pod(name + "-abc-1", ns, waiting=reason, owner=("ReplicaSet", None) if item["kind"] == "Deployment" else ("StatefulSet", name))
            self.assertEqual(found(checks.check_workloads([item, p]))[0][1:], ("broken", None))

    def test_rollout_is_not_a_fault_but_a_failed_one_is(self):
        p = pod("hermes-new-1", ready=False)
        self.assertEqual(found(checks.check_workloads([deployment("hermes", ready=0, progressing="ReplicaSetUpdated"), p]))[0][1], "starting")
        self.assertEqual(found(checks.check_workloads([deployment("hermes", ready=0, progressing="ProgressDeadlineExceeded", status="False"), p]))[0][1], "broken")

    def test_scaled_to_zero_is_reported(self):
        r = checks.check_workloads([deployment("openviking", "openviking", want=0, ready=0)])[0]
        self.assertEqual((r["status"], r["fix"]), ("broken", None))
        self.assertIn("--replicas=1", r["owner"])


class Jobs(unittest.TestCase):
    def test_only_the_newest_run_counts(self):
        ok = [cronjob("m"), job("m-1", "m", failed=1, created="2027-01-15T01:00:00Z"), job("m-2", "m", succeeded=1, created="2027-01-15T02:00:00Z")]
        self.assertEqual(found(checks.check_jobs(ok, NOW)), [])
        bad = [cronjob("m"), job("m-1", "m", succeeded=1, created="2027-01-15T01:00:00Z"), job("m-2", "m", failed=1, created="2027-01-15T02:00:00Z")]
        self.assertEqual(found(checks.check_jobs(bad, NOW)), [("cron:hermes/m", "broken", None)])

    def test_missed_schedule_and_suspended(self):
        self.assertEqual(found(checks.check_jobs([cronjob("repo-maintainer", last="2027-01-15T05:00:00Z")], NOW))[0][1], "broken")
        self.assertEqual(found(checks.check_jobs([cronjob("repo-maintainer", last="2027-01-15T05:00:00Z", suspend=True)], NOW))[0][1], "off")

    def test_stuck_job_is_left_to_the_owner(self):
        r = checks.check_jobs([cronjob("m"), job("m-1", "m", active=1, start="2027-01-15T01:00:00Z")], NOW)[0]
        self.assertEqual((r["key"], r["fix"]), ("job:hermes/m-1", None))
        self.assertIn("delete job m-1", r["owner"])


class Flux(unittest.TestCase):
    def test_flux(self):
        rows = found(checks.check_flux([flux("a"), flux("realm", "kustomize build failed: bad yaml", "False"), flux("x", "dependency 'flux-system/realm' is not ready", "False"),
                                        flux("s", suspend=True), flux("flux-system", "timeout", "False", kind="GitRepository")]))
        self.assertEqual(rows, [("flux:kustomization/realm", "broken", "flux kustomization flux-system realm"), ("flux:kustomization/x", "starting", None),
                                ("flux:kustomization/s", "broken", None), ("flux:gitrepository/flux-system", "broken", "flux source-git flux-system flux-system")])


class GpuOff(unittest.TestCase):
    """scripts/gpu.sh off (spec 25): the model server is not ready on purpose, and nothing may bring it back."""
    def judge(self, off):
        items = [deployment("ollama", "ollama", ready=0), pod("ollama-abc-1", "ollama", ready=False), deployment("hermes", ready=0), pod("hermes-abc-1", ready=False)]
        stages = [flux("inference", "health check failed", "False"), flux("apps", "health check failed", "False")]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(common, "STATE", d):
            if off:
                pathlib.Path(d, "gpu-off").touch()
            return {key: (status, bool(fix)) for key, status, fix in found(checks.check_workloads(items) + checks.check_flux(stages))}

    def test_freed_card_is_off_and_other_faults_still_count(self):
        r = self.judge(True)
        self.assertEqual(r["service:ollama/ollama"], ("off", False))
        self.assertEqual(r["flux:kustomization/inference"], ("off", False))
        self.assertEqual(r["service:hermes/hermes"], ("broken", True))
        self.assertEqual(r["flux:kustomization/apps"], ("broken", True))

    def test_without_the_flag_it_is_a_fault(self):
        r = self.judge(False)
        self.assertEqual(r["service:ollama/ollama"], ("broken", True))
        self.assertEqual(r["flux:kustomization/inference"], ("broken", True))


class Mesh(unittest.TestCase):
    def setUp(self):
        self.pods = [pod("a-1-1", "litellm", uid="A"), pod("b-1-1", "litellm", uid="B"), pod("host-1-1", "litellm", uid="H", hostNetwork=True),
                     pod("other-1-1", "kube-system", uid="O")]

    def names(self, dump):
        return [p["metadata"]["name"] for p in mesh.gaps(self.pods, {"litellm"}, {"n1": dump}, NOW)]

    def test_enrolment_comes_from_ztunnel_itself(self):
        self.assertEqual(self.names({"workloadState": {"A": {"state": "Up"}, "B": {"state": "Up"}}}), [])
        self.assertEqual(self.names({"workloadState": {"A": {"state": "Up"}, "B": {"state": "Draining"}}}), ["b-1-1"])
        self.assertEqual(self.names({"workloadState": {"A": {"state": "Up"}}}), ["b-1-1"])

    def test_changed_dump_format_is_cannot_check(self):
        with self.assertRaises(mesh.CannotCheck):
            self.names({"workloads": []})

    def test_opted_out_and_new_pods(self):
        self.pods[0]["metadata"]["labels"]["istio.io/dataplane-mode"] = "none"
        self.pods[1]["status"]["startTime"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 20))
        self.assertEqual(self.names({"workloadState": {}}), [])


class Proxy(unittest.TestCase):
    def test_answers(self):
        for line, online, status, fix in (("HTTP/1.1 200 Connection established", True, "ok", None), ("error: TimeoutError", True, "broken", "restart egress-proxy/squid"),
                                          ("HTTP/1.1 503 Service Unavailable", True, "broken", "restart egress-proxy/squid"), ("HTTP/1.1 503 Service Unavailable", False, "unknown", None),
                                          ("HTTP/1.1 403 Forbidden", True, "broken", None)):
            r = checks.judge_proxy(line, online)
            self.assertEqual((r["status"], r["fix"]), (status, fix), line)


class FromHermes(unittest.TestCase):
    items = [pod("hermes-abc-1", owner=("ReplicaSet", "hermes-abc")), deployment("openviking", ns="openviking")]

    def ask(self, answer, items=None):
        fake = FakeRun(("exec", answer if isinstance(answer, tuple) else json.dumps(answer)))
        with mock.patch.object(checks, "run", fake):
            return checks.check_from_hermes(items or self.items), fake

    def test_reached(self):
        out, _ = self.ask({"http": {"openviking/openviking": 200}, "stops": []})
        self.assertEqual([(r["key"], r["status"]) for r in out], [("calls", "ok")])

    def test_ready_but_refused_is_broken_and_never_repaired_by_itself(self):
        out, _ = self.ask({"http": {"openviking/openviking": "URLError"}, "stops": []})
        self.assertEqual([(r["key"], r["status"], r["fix"]) for r in out], [("call:openviking/openviking", "broken", None)])

    def test_only_what_is_deployed_and_ready_is_called(self):
        scripts = []
        fake = lambda args, timeout=30, stdin=None: (scripts.append(stdin), (0, '{"http": {}, "stops": []}', ""))[1]
        with mock.patch.object(checks, "run", fake):
            checks.check_from_hermes(self.items + [deployment("litellm", ns="litellm", ready=0)])
        self.assertIn("openviking.openviking.svc", scripts[0])
        self.assertNotIn("litellm.litellm.svc", scripts[0])

    def test_a_stop_file_is_shown_as_off(self):
        out, _ = self.ask({"http": {"openviking/openviking": 200}, "stops": ["claude-haiku/disabled"]})
        self.assertEqual([r["status"] for r in out], ["ok", "off"])

    def test_no_answer_is_unknown_and_no_live_hermes_is_nothing(self):
        self.assertEqual([r["status"] for r in self.ask((1, "", "x"))[0]], ["unknown"])
        self.assertEqual(self.ask({}, [deployment("openviking", ns="openviking")])[0], [])

    def test_the_script_runs(self):
        import subprocess, sys
        text = checks.FROM_HERMES % ([("a/b", "http://127.0.0.1:1/health")], checks.STOP_FILES)
        r = subprocess.run([sys.executable, "-I", "-"], input=text, capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(r.stdout), {"http": {"a/b": "URLError"}, "stops": []}, r.stderr)


class Model(unittest.TestCase):
    def line(self, ago, text):
        return time.strftime("%Y-%m-%dT%H:%M:%S.0Z ", time.gmtime(NOW - ago)) + text

    def judge(self, *lines):
        r = checks.judge_model("\n".join(self.line(*l) for l in lines), NOW)
        return r["status"], r["fix"]

    def test_stuck_even_while_the_embedder_goes_on(self):
        self.assertEqual(self.judge((1800, "slot launch_slot_: id 0 | task 77 | processing task, is_child = 0"), (1700, "slot x: id 0 | task 77 | n_gen = 10, tg = 40.0"),
                                    (300, "slot launch_slot_: id 0 | task 3 | processing task"), (299, "slot release: id 0 | task 3 | stop processing"),
                                    (299, "srv update_slots: all slots are idle")), ("broken", "unload-model"))

    def test_long_reply_with_progress_is_fine(self):
        self.assertEqual(self.judge((1800, "slot launch_slot_: id 0 | task 77 | processing task"), (30, "slot x: id 0 | task 77 | n_gen = 900, tg = 40.0"))[0], "ok")

    def test_server_restart_ends_old_tasks(self):
        self.assertEqual(self.judge((1800, "slot launch_slot_: id 0 | task 77 | processing task"), (1000, 'msg="llama-server started in 1.25 seconds"'))[0], "ok")

    def test_every_call_fails(self):
        bad = '[GIN] 2027/01/01 - 21:55:05 | 500 |    4.34s |      10.42.0.58 | POST     "/v1/chat/completions"'
        self.assertEqual(self.judge((60, bad), (50, bad), (40, bad))[1], "unload-model")
        self.assertEqual(self.judge((60, bad), (50, bad), (40, bad.replace("500", "200")))[0], "ok")


class ModelLocalTime(Model):
    """The same cases in the form that kubectl really writes on this PC: local time with an offset."""
    def line(self, ago, text):
        return time.strftime("%Y-%m-%dT%H:%M:%S.017323647-06:00 ", time.gmtime(NOW - ago - 6 * 3600)) + text

    def test_offsets(self):
        want = checks.parse_time("2027-01-02T02:34:00Z")
        for text in ("2027-01-01T20:34:00.794057210-06:00 slot", "2027-01-02T08:04:00+05:30", "2027-01-02T02:34:00.5Z", "2027-01-02T02:34:00"):
            self.assertEqual(checks.parse_time(text), want, text)
        for text in ("", None, "slot print_timing", "2027-13-45T99:00:00Z"):
            self.assertIsNone(checks.parse_time(text))


class RemoteControl(unittest.TestCase):
    good = {"installed": True, "running": True, "logged_in": True, "api_key_in_env": False, "login_expires_at": "2027-02-19T22:17:07.016Z"}

    def judge(self, **change):
        r = checks.judge_remote_control("dsm-shai", dict(self.good, **change), NOW)
        return r["status"], r["fix"]

    def test_states(self):
        self.assertEqual(self.judge(), ("ok", None))
        self.assertEqual(self.judge(running=False), ("broken", "restart-unit claude-remote-control@dsm-shai.service"))
        self.assertEqual(self.judge(running=False, logged_in=False), ("broken", None))         # only the owner can log in
        self.assertEqual(self.judge(login_expires_at="2027-01-17T22:17:07.016Z"), ("broken", None))
        self.assertEqual(self.judge(api_key_in_env=True), ("broken", None))
        self.assertEqual(checks.judge_remote_control("x", None, NOW)["status"], "unknown")


class Host(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = (common.STATE, checks.CONF, checks.run)
        common.STATE = checks.CONF = self.tmp.name
        self.addCleanup(self.restore)

    def restore(self):
        common.STATE, checks.CONF, checks.run = self.old

    def put(self, name, text):
        pathlib.Path(self.tmp.name, name).write_text(text)

    def test_not_configured_is_not_broken(self):
        self.assertEqual(checks.check_telegram()[0]["status"], "not_configured")
        self.assertEqual(checks.check_heartbeat(NOW)[0]["status"], "not_configured")
        self.assertEqual([r["status"] for r in checks.check_backups(NOW, False)], ["broken", "not_configured", "not_configured"])

    def test_telegram_delivery(self):
        self.put("telegram.env", "TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_ID=5\n")
        checks.run = FakeRun(("curl", '{"ok":true,"result":{}}'))
        self.assertEqual(checks.check_telegram()[0]["status"], "ok")
        self.assertNotIn("123:abc", " ".join(checks.run.calls))                                # never in an argument
        self.put("notify.log", "2027-01-01T00:00:00+00:00 FAILED(x) warn: y\n")
        self.assertEqual(checks.check_telegram()[0]["status"], "broken")
        checks.run = FakeRun(("curl", '{"ok":false,"description":"Unauthorized"}'))
        self.assertEqual(checks.check_telegram()[0]["status"], "broken")

    def test_ages(self):
        iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(NOW - ago))
        self.put("last-success", iso(27 * 3600)); self.put("offsite-last-success", iso(3600)); self.put("restore-drill-last-success", iso(86400))
        self.assertEqual([r["status"] for r in checks.check_backups(NOW, True)], ["broken", "ok", "ok"])
        self.put("restore-drill-last-result", "failed 2027 x")
        self.assertEqual([r["status"] for r in checks.check_backups(NOW, True)], ["broken", "ok", "broken"])


if __name__ == "__main__":
    unittest.main()
