import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ops  # noqa: E402


def pod(name, owner="ReplicaSet", phase="Running"):
    return {"metadata": {"name": name, "ownerReferences": [{"kind": owner}]},
            "status": {"phase": phase, "containerStatuses": [{"ready": True, "restartCount": 0}]}}


class FakeKube:
    def __init__(self, stuck=False, log=None):
        self.restarts, self.stuck, self.log = [], stuck, log or {}

    def pods(self, ns, app):
        if ns == "hermes" and ("hermes", "hermes") in self.restarts and not self.stuck:
            return [pod("hermes-new")]
        return [pod(app + "-old"), pod(app + "-cron", owner="Job"), pod(app + "-done", phase="Succeeded")]

    def logs(self, ns, name, container=None):
        return self.log.get(ns, "")

    def restart(self, ns, name, stamp):
        self.restarts.append((ns, name))


class Commands(unittest.TestCase):
    def test_free_restarts_hermes_then_ollama(self):
        kube = FakeKube()
        self.assertIn("Freed", ops.answer("free", kube))
        self.assertEqual(kube.restarts, [("hermes", "hermes"), ("ollama", "ollama")])

    def test_ollama_is_left_alone_while_the_old_hermes_pod_lives(self):
        kube = FakeKube(stuck=True)
        self.assertIn("left alone", ops.free(kube, sleep=lambda s: None))
        self.assertEqual(kube.restarts, [("hermes", "hermes")])

    def test_only_an_exact_command_acts(self):
        for text in ("please free the slot", "free?", "### Task:\nGive a title to: free", ""):
            kube = FakeKube()
            ops.answer(text, kube)
            self.assertEqual(kube.restarts, [], text)

    def test_status_reports_events_without_log_text(self):
        kube = FakeKube(log={
            "hermes": "2027-01-01 15:05:57,233 WARNING x: Non-streaming API call stale for 90s SECRET",
            "litellm": 'INFO: "POST /v1/chat/completions HTTP/1.1" 429 Too Many Requests',
            "ollama": "slot launch_slot_: id 0 | task 1 | processing task\nslot print_timing: n_gen =    900, tg =  45.00 t/s"})
        reply = ops.answer("status", kube)
        for part in ("busy: 900 tokens", "time limit: 1", "LiteLLM refused 1", "Send `free`"):
            self.assertIn(part, reply)
        self.assertNotIn("SECRET", reply)

    def test_idle_after_all_slots_are_idle(self):
        self.assertEqual(ops.model_state("x | processing task\nsrv update_slots: all slots are idle"), "idle")

    def test_content_parts(self):
        self.assertEqual(ops.last_user_text({"messages": [{"role": "user", "content": [{"type": "text", "text": "status"}]}]}), "status")


if __name__ == "__main__":
    unittest.main()
