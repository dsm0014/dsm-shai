"""Offline tests for the pod's side of the emergency commands (spec 26), and one pass through plugin, relay and host runner together."""
import importlib.util
import os
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest

HERE = pathlib.Path(__file__).resolve()
ROOT = HERE.parents[4]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = load("dsm_control", HERE.parents[1] / "dsm-control/__init__.py")


class Plugin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = plugin.CONTROL_DIR = tmp.name

    def test_rename_only_the_bare_command(self):
        for text, new in {"/status": "/dsm-status", "/STATUS ": "/dsm-status", "/pause@my_bot": "/dsm-pause", "/undo": "/dsm-undo",
                          "/pause off": None, "/undo 1": None, "/status full": None, "please /status": None, "/statuses": None,
                          "": None, None: None}.items():
            self.assertEqual(plugin.rename_builtin(text), new, text)
        self.assertIsNone(plugin.on_message(types.SimpleNamespace(text="hello")))

    def test_not_connected_says_nothing_was_done(self):
        self.assertIn("nothing was done", plugin.ask_host("fix"))
        self.assertEqual(os.listdir(self.dir), [])

    def test_unanswered_request_is_withdrawn(self):
        pathlib.Path(self.dir, "runner-alive").write_text("")
        self.assertIn("withdrawn", plugin.ask_host("fix", wait=0.3))
        self.assertEqual(os.listdir(os.path.join(self.dir, "requests")), [])

    def test_only_fixed_words(self):
        self.assertEqual(plugin.ask_host("rm -rf /"), "Unknown request.")
        for bad in ("", "sideways", "off; reboot", None):
            self.assertIn("Usage", plugin.gpu(bad))

    def test_commands_answer_while_busy(self):
        seen = {}
        plugin.register(types.SimpleNamespace(register_hook=lambda *a: None,
                                              register_command=lambda name, handler, **k: seen.__setitem__(name, k["busy_policy"])))
        self.assertEqual(seen, {n: "dispatch" for n in ("dsm-status", "fix", "gpu", "dsm-pause", "dsm-undo")})

    def test_end_to_end_with_relay_and_runner(self):
        scripts = pathlib.Path(self.dir, "scripts")
        scripts.mkdir()
        (scripts / "status.sh").write_text("echo all well; echo args=$#\n")
        (scripts / "fix.sh").write_text("echo later; exit 3\n")
        (scripts / "gpu-off.sh").write_text("echo broke; exit 7\n")
        os.makedirs(os.path.join(self.dir, "requests"))
        pathlib.Path(self.dir, "requests", "a" * 32).write_text("fix")  # left from before the connection: must not run
        os.environ["DSM_CONTROL_DIR"] = self.dir
        runner = load("runner", ROOT / "scripts/hermes-control-runner.py")
        runner.SCRIPTS, runner.NOTIFY, runner.STATE = str(scripts), "/nonexistent", os.path.join(self.dir, "state")
        relay = HERE.parents[1] / "relay.py"
        # timeout ends the relay, and with it serve().
        thread = threading.Thread(target=runner.serve, args=(["timeout", "6", sys.executable, "-I", str(relay)],))
        thread.start()
        while not plugin.runner_connected():
            time.sleep(0.05)
        time.sleep(0.3)
        self.assertEqual(plugin.ask_host("status"), "all well\nargs=0")
        self.assertEqual(plugin.ask_host("fix"), "later")
        self.assertEqual(plugin.gpu("off"), "FAILED (exit 7)\nbroke")
        self.assertIn("not available yet", plugin.ask_host("undo"))
        thread.join()
        log = pathlib.Path(self.dir, "state", "control.jsonl").read_text()
        self.assertEqual(log.count('"word": "fix"'), 1)


if __name__ == "__main__":
    unittest.main()
