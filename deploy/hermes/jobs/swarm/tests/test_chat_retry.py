"""call_chat retries transient LiteLLM failures: 3 attempts, 5 s sleep after each failed attempt. Key and permission errors fail at once."""
import io, os, sys, unittest, urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import workers  # noqa: E402

OK_BODY = b'{"choices":[{"message":{"content":"hi"}}],"usage":{"total_tokens":3}}'


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(b""))


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ChatRetry(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"LITELLM_HERMES_KEY": "k"})
        self.env.start()
        self.sleep = mock.patch.object(workers.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def run_with(self, effects):
        with mock.patch.object(workers.urllib.request, "urlopen", side_effect=effects) as up:
            try:
                return workers.call_chat("p"), up.call_count
            except workers.WorkerError as e:
                return e, up.call_count

    def test_connection_reset_then_success_is_retried(self):
        (text, usage), calls = self.run_with([OSError("reset"), Response(OK_BODY)])
        self.assertEqual((text, calls), ("hi", 2))
        self.sleep.assert_called_once_with(5)

    def test_gives_up_after_three_attempts_with_two_sleeps(self):
        err, calls = self.run_with([OSError("reset")] * 3)
        self.assertIsInstance(err, workers.WorkerError)
        self.assertEqual(calls, 3)
        self.assertEqual(self.sleep.call_count, 2)  # no sleep after the last attempt

    def test_503_is_retried(self):
        (text, _), calls = self.run_with([http_error(503), Response(OK_BODY)])
        self.assertEqual((text, calls), ("hi", 2))

    def test_429_is_retried(self):
        (text, _), calls = self.run_with([http_error(429), Response(OK_BODY)])
        self.assertEqual(calls, 2)

    def test_403_fails_at_once(self):
        err, calls = self.run_with([http_error(403)])
        self.assertEqual(calls, 1)
        self.assertEqual(err.code, 403)
        self.sleep.assert_not_called()

    def test_success_first_time_does_not_sleep(self):
        (text, _), calls = self.run_with([Response(OK_BODY)])
        self.assertEqual((text, calls), ("hi", 1))
        self.sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
