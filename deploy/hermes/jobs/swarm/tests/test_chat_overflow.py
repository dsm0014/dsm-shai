"""Overflow (spec 13 amendment 2026-12-10): a chat-tier call goes to Haiku at once when the swarm's chat semaphore is full or
LiteLLM answers 429, unless the orchestrator is "chat". Haiku caps apply; a refused or capped Haiku falls back to the local path."""
import io, os, sys, unittest, urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import lib, swarm, workers  # noqa: E402


def make_run(orch="haiku", max_haiku=10):
    with mock.patch.dict(os.environ, {"SWARM_ORCHESTRATOR": orch}):
        return swarm.Run({"name": "t", "goal": "g", "max_haiku_calls": max_haiku}, [])


def fill_chat_slots(run):
    for _ in range(swarm.CHAT_PARALLEL):
        run.sem["chat"].acquire()


class Overflow(unittest.TestCase):
    def setUp(self):
        self.chat = mock.patch.object(workers, "call_chat", return_value=("local", {"total_tokens": 4})).start()
        self.haiku = mock.patch.object(workers, "call_haiku", return_value=("remote", {})).start()
        self.sleep = mock.patch.object(workers.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_semaphore_full_goes_to_haiku(self):
        run = make_run()
        fill_chat_slots(run)
        self.assertEqual(run.call("chat", "p"), "remote")
        self.chat.assert_not_called()
        self.sleep.assert_not_called()
        self.assertEqual(run.calls, {"chat": 0, "haiku": 1, "overflow": 1})

    def test_429_goes_to_haiku_without_sleeping(self):
        run = make_run()
        self.chat.side_effect = workers.ChatBusy("busy", 429)
        self.assertEqual(run.call("chat", "p"), "remote")
        self.assertEqual(self.chat.call_count, 1)
        self.assertTrue(self.chat.call_args.kwargs["busy_raises"])
        self.sleep.assert_not_called()
        self.assertEqual(run.calls, {"chat": 0, "haiku": 1, "overflow": 1})

    def test_chat_orchestrator_never_overflows(self):
        run = make_run("chat")
        self.chat.side_effect = None
        self.assertEqual(run.call("chat", "p"), "local")
        self.assertFalse(self.chat.call_args.kwargs.get("busy_raises"))
        self.haiku.assert_not_called()
        self.assertEqual(run.calls, {"chat": 1, "haiku": 0, "overflow": 0})

    def test_chat_orchestrator_waits_for_the_semaphore(self):
        run = make_run("chat")
        fill_chat_slots(run)
        done = []
        import threading
        t = threading.Thread(target=lambda: done.append(run.call("chat", "p")), daemon=True)
        t.start()
        t.join(0.3)
        self.assertTrue(t.is_alive())  # blocked, not overflowed
        self.haiku.assert_not_called()
        run.sem["chat"].release()
        t.join(5)
        self.assertEqual(done, ["local"])

    def test_haiku_capped_falls_back_to_local(self):
        run = make_run(max_haiku=0)
        self.chat.side_effect = [workers.ChatBusy("busy", 429), ("local", {})]
        self.assertEqual(run.call("chat", "p"), "local")
        self.haiku.assert_not_called()
        self.assertEqual(run.calls, {"chat": 1, "haiku": 0, "overflow": 0})
        self.assertFalse(self.chat.call_args.kwargs.get("busy_raises"))  # the old path: retries the 429s

    def test_haiku_unavailable_falls_back_and_is_not_counted(self):
        run = make_run()
        self.haiku.side_effect = workers.HaikuUnavailable("daily cap", 5)
        fill_chat_slots(run)
        mock.patch.object(run.sem["chat"], "acquire", side_effect=[False, True]).start()
        self.assertEqual(run.call("chat", "p"), "local")
        self.assertEqual(run.calls, {"chat": 1, "haiku": 0, "overflow": 0})

    def test_overflow_counts_toward_max_haiku_calls(self):
        run = make_run(max_haiku=1)
        fill_chat_slots(run)
        self.assertEqual(run.call("chat", "a"), "remote")
        with self.assertRaises(swarm.Capped):
            run.call("haiku", "b")  # the overflow call used the only Haiku call
        self.assertEqual(run.calls["haiku"], 1)

    def test_json_mode_reply_must_parse(self):
        run = make_run()
        fill_chat_slots(run)
        self.haiku.return_value = ('Here you go: {"steps": []}', {})
        self.assertIn("steps", run.call("chat", "p", json_mode=True))
        self.assertEqual(run.calls["overflow"], 1)
        self.haiku.return_value = ("no json here", {})
        mock.patch.object(run.sem["chat"], "acquire", side_effect=[False, True]).start()
        self.assertEqual(run.call("chat", "p", json_mode=True), "local")  # unparseable: local path
        self.assertEqual(run.calls["overflow"], 1)

    def test_normal_call_stays_local(self):
        run = make_run()
        self.assertEqual(run.call("chat", "p"), "local")
        self.haiku.assert_not_called()
        self.assertEqual(run.calls, {"chat": 1, "haiku": 0, "overflow": 0})
        self.assertEqual(run.chat_tokens, 4)


class ChatBusyRaise(unittest.TestCase):
    def test_429_raises_chat_busy_without_retry(self):
        err = urllib.error.HTTPError("http://x", 429, "e", {}, io.BytesIO(b""))
        with mock.patch.dict(os.environ, {"LITELLM_HERMES_KEY": "k"}), \
                mock.patch.object(workers.time, "sleep") as sleep, \
                mock.patch.object(workers.urllib.request, "urlopen", side_effect=[err]) as up:
            with self.assertRaises(workers.ChatBusy):
                workers.call_chat("p", busy_raises=True)
            self.assertEqual(up.call_count, 1)
            sleep.assert_not_called()

    def test_503_still_retried_with_busy_raises(self):
        err = urllib.error.HTTPError("http://x", 503, "e", {}, io.BytesIO(b""))
        ok = io.BytesIO(b'{"choices":[{"message":{"content":"hi"}}]}')
        with mock.patch.dict(os.environ, {"LITELLM_HERMES_KEY": "k"}), mock.patch.object(workers.time, "sleep"), \
                mock.patch.object(workers.urllib.request, "urlopen", side_effect=[err, ok]) as up:
            self.assertEqual(workers.call_chat("p", busy_raises=True)[0], "hi")
            self.assertEqual(up.call_count, 2)


class Metrics(unittest.TestCase):
    def test_overflow_counter(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d, mock.patch.object(lib, "STATE", d):
            body = lib.write_metrics([{"status": "ok", "haiku_calls": 3, "overflow_calls": 2}, {"status": "ok", "haiku_calls": 1}])
        self.assertIn("swarm_chat_overflow_total 2", body)
        self.assertIn("swarm_haiku_calls_total 4", body)


if __name__ == "__main__":
    unittest.main()
