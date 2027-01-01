"""Verifier use in run_step. A file-writing step is not judged by cites_inputs (it returns a whole file, which need not name its own
path), a summary step still is, and a failed step says why in its message. The model call is replaced by a fixed reply; offline."""
import tempfile, unittest

import helpers  # noqa: F401  (sets the state directories and the import path, as the other tests do)
import swarm


def make_run(task):
    run = swarm.Run(task, ["--run-id", "verifier-reasons"])
    run.dir = tempfile.mkdtemp(prefix="vr-")
    return run


def reply_with(run, text):
    run.call = lambda tier, prompt, json_mode=False: text
    run.step_prompt = lambda step, items: "prompt"


STEP = {"id": "s1", "tag": "normal", "inputs": ["docs/a.md"], "orig_len": 0}


class CitesInputsOnlyForSummaries(unittest.TestCase):
    def test_a_file_writing_step_may_omit_its_own_path(self):
        run = make_run({"verifiers": ["file_block", "keeps_size"]})
        reply_with(run, "```file\nThe whole new file, which never says its own name.\n```")
        run.run_step(dict(STEP), [])
        self.assertIn("s1", run.outputs)
        self.assertTrue(run.steps[-1]["ok"])

    def test_a_summary_step_must_still_name_its_input(self):
        run = make_run({"verifiers": []})
        reply_with(run, "A summary that never names the file it was given.")
        with self.assertRaises(swarm.Failed) as cm:
            run.run_step(dict(STEP), [])
        self.assertIn("cites_inputs: does not mention input docs/a.md", str(cm.exception))


class FailureSaysWhy(unittest.TestCase):
    def test_the_message_carries_the_last_verifier_reason(self):
        run = make_run({"verifiers": ["file_block"]})
        reply_with(run, "Here is the file, but not in a fenced block.")
        with self.assertRaises(swarm.Failed) as cm:
            run.run_step(dict(STEP), [])
        msg = str(cm.exception)
        self.assertIn("step s1 failed its verifier", msg)
        self.assertIn("file_block: no fenced file block", msg)

    def test_the_message_never_carries_the_model_text(self):
        run = make_run({"verifiers": ["file_block"]})
        reply_with(run, "SECRET-MODEL-TEXT without a fenced block")
        with self.assertRaises(swarm.Failed) as cm:
            run.run_step(dict(STEP), [])
        self.assertNotIn("SECRET-MODEL-TEXT", str(cm.exception))


class FileWrittenTwice(unittest.TestCase):
    """Qwen 3.8 with thinking off sometimes returns the file twice; the whole-file checks passed such a reply."""
    def check(self, text, orig=""):
        import verifiers
        return verifiers.run(["file_block", "keeps_size"], text, {"orig_text": orig, "orig_len": len(orig)})

    def test_a_second_file_fence_or_a_stray_think_tag_fails(self):
        self.assertFalse(self.check("```file\n# A\nx\n```\n```file\n# A\nx\n```")[0])
        self.assertFalse(self.check("```file\n# A\nx\n```\n</think>\n\n```markdown\n# A\nx\n```")[0])

    def test_one_copy_and_ordinary_inner_fences_pass(self):
        self.assertTrue(self.check("```file\n# A\n```sh\nls\n```\nx\n```")[0])
        orig = "# A\n```file\nx\n```\n"  # a document that already shows the fence keeps it
        self.assertTrue(self.check("```file\n" + orig + "more\n```", orig)[0])


class SwarmCallsDoNotThink(unittest.TestCase):
    def test_call_chat_sends_reasoning_effort_none(self):
        import io, json
        from unittest import mock
        import workers
        with mock.patch.object(workers.urllib.request, "urlopen", return_value=io.BytesIO(b'{"choices":[{"message":{"content":"hi"}}]}')) as up:
            self.assertEqual(workers.call_chat("p")[0], "hi")
        self.assertEqual(json.loads(up.call_args[0][0].data)["reasoning_effort"], "none")


if __name__ == "__main__":
    unittest.main()
