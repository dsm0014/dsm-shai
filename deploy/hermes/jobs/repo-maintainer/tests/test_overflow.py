"""The maintainer's local reviewer mode (`reviewer: chat`) is the owner's local-only choice: spec 13 amendment 2026-12-10 never
overflows it to Haiku. Its call keeps the old path (call_chat retries 429s) and call_haiku is never reached."""
import unittest
from unittest import mock

from helpers import maint

workers = maint.workers


class LocalReviewerNeverOverflows(unittest.TestCase):
    def test_chat_reviewer_does_not_use_haiku_on_429(self):
        files = [{"filename": "a.md", "additions": 1, "deletions": 0, "patch": "+x"}]
        with mock.patch.object(workers, "call_chat", side_effect=workers.WorkerError("chat HTTP 429", 429)) as chat, \
                mock.patch.object(workers, "call_haiku") as haiku:
            v = maint._review({"reviewer": "chat"}, {"text": "t"}, files, {"haiku": 0})
        haiku.assert_not_called()
        self.assertEqual(chat.call_count, 1)
        self.assertNotIn("busy_raises", chat.call_args.kwargs)
        self.assertEqual(v["verdict"], "fix")


if __name__ == "__main__":
    unittest.main()
