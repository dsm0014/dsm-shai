import importlib.util
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("network_matrix", ROOT / "scripts/network-matrix.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class NetworkMatrixTest(unittest.TestCase):
    def test_both_kinds_of_difference_are_found(self):
        self.assertEqual(m.differences("hermes-tasks", {"litellm": "open", "openviking": "ConnectionResetError"}), [])
        self.assertIn("must be refused", m.differences("hermes-tasks", {"openviking": "open"})[0])
        self.assertIn("must be open", m.differences("hermes-tasks", {"litellm": "TimeoutError"})[0])

    def test_a_missing_service_is_not_called_refused(self):
        self.assertIn("does not exist", m.differences("hermes-tasks", {"openviking": "no such name"})[0])

    def test_every_service_starts_closed(self):
        text = (ROOT / "deploy/network/ingress.yaml").read_text()
        closed = set(re.findall(r"name: default-deny-ingress, namespace: ([\w-]+)", text))
        self.assertLessEqual({h.split(".")[1] for h, _, _ in m.CALLERS.values()}, closed)

    def test_delegated_work_never_reaches_memory(self):
        text = (ROOT / "deploy/network/ingress.yaml").read_text()
        block = text[text.index("name: openviking-callers"):].split("\n---")[0]
        self.assertNotIn("hermes-tasks", block)
        self.assertNotIn("hermes-tasks", m.CALLERS["openviking"][2])


if __name__ == "__main__":
    unittest.main()
