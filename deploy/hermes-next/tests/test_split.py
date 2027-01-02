"""The private chat (hermes-next) and the delegated tasks (hermes-tasks) must share nothing that holds data (spec 26). Delegated answers go
to Anthropic, so a later change that mounts a private volume or key into hermes-tasks has to fail here. Reads the manifests as text and
needs no cluster and no YAML library."""
import json
import pathlib
import re
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]


def code(path):
    """The file without comments."""
    return re.sub(r"(^|\s)#.*", "", path.read_text(encoding="utf-8"))


TASKS, CHAT = code(HERE / "tasks.yaml"), code(HERE / "hermes-next.yaml")


class Split(unittest.TestCase):
    def names(self, pattern, text):
        return set(re.findall(pattern, text))

    def test_tasks_mounts_only_its_own_volume(self):
        self.assertEqual(self.names(r"claimName: ([\w-]+)", TASKS), {"hermes-tasks-home"})
        self.assertNotIn("hermes-tasks-home", CHAT)
        self.assertNotIn("hostPath", TASKS)

    def test_tasks_reads_only_its_own_secret_and_config(self):
        self.assertEqual(self.names(r"secretKeyRef: \{name: ([\w-]+)", TASKS), {"hermes-tasks"})
        self.assertNotRegex(TASKS, r"secretName|secretRef|projected")
        self.assertEqual(self.names(r"(?:configMap|configMapRef): \{name: ([\w-]+)", TASKS), {"hermes-tasks-config", "hermes-next-env"})
        self.assertNotIn("name: hermes-tasks,", CHAT)
        self.assertNotIn("hostPID", TASKS + CHAT)

    def test_chat_takes_no_known_api_key_and_not_the_shared_memory(self):
        self.assertNotIn("API_SERVER_KEY", CHAT)
        self.assertNotIn("hermes-secrets", CHAT)

    def test_tasks_reaches_no_memory(self):
        self.assertNotIn("mcp_servers", code(HERE / "config.yaml") + code(HERE / "config-tasks.yaml"))
        policies = code(HERE / "networkpolicy.yaml").split("\n---")
        tasks = [p for p in policies if "app.kubernetes.io/name: hermes-tasks" in p]
        self.assertEqual(len(tasks), 1)
        self.assertEqual(self.names(r"kubernetes.io/metadata.name: ([\w-]+)", tasks[0]), {"kube-system", "llamacpp", "egress-proxy"})
        self.assertIn("ingress: []", tasks[0])
        mesh = (code(ROOT / "deploy/istio/policies/policies.yaml") + "\n---" + code(ROOT / "deploy/llamacpp/mesh-policy.yaml")).split("\n---")
        allowed = [re.search(r"metadata: \{name: ([\w-]+)", p)[1] for p in mesh if "sa/hermes-tasks" in p]
        self.assertEqual(allowed, ["litellm-gateway", "chat-callers"])

    def test_skill_talks_to_tasks_only(self):
        script = code(ROOT / ".claude/skills/ask-hermes/ask_hermes.py")
        self.assertIn("deploy/hermes-tasks", script)
        self.assertNotIn("deploy/hermes-next", script.split('"""', 2)[2].replace("deploy/hermes-next/README.md", ""))

    def test_model_key_allows_chat_only(self):
        keys = {k["key_alias"]: k["models"] for k in json.loads((ROOT / "deploy/litellm/key-reconcile/keys.json").read_text())["keys"]}
        self.assertEqual((keys["hermes-next"], keys["hermes-tasks"]), (["chat"], ["chat"]))


if __name__ == "__main__":
    unittest.main()
