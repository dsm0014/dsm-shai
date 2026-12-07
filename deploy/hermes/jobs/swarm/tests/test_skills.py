"""Skill source (spec 19): fetching the owner's skills repo into a cache and reading one skill's text. A real local git repository
stands in for GitHub (SWARM_SKILLS_URL); nothing leaves the machine."""
import os, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
if PARENT not in sys.path:
    sys.path.insert(0, PARENT)
import skills

GIT_ID = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
          "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env=dict(os.environ, **GIT_ID)).stdout.strip()


def make_skills_repo(root, files, name="skills-src"):
    d = os.path.join(root, name)
    os.makedirs(d)
    git(d, "init", "-q")
    git(d, "symbolic-ref", "HEAD", "refs/heads/main")
    for rel, text in files.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if text.startswith("->"):
            os.symlink(text[2:], p)
        else:
            with open(p, "w") as f:
                f.write(text)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "skills")
    return d


FILES = {
    ".claude/skills/demo/SKILL.md": "---\nname: demo\ndescription: d\n---\nSKILLBODY write the spec\n",
    ".claude/agents/specter/demo/explore.md": "---\nname: x\n---\nAGENTBODY explore\n",
    ".claude/skills/big/SKILL.md": "---\nname: big\n---\n" + "x" * 500,
}


class SkillSource(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="skills-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.src = make_skills_repo(self.root, FILES)
        self.cache = os.path.join(self.root, "cache")
        env = {"SWARM_SKILLS_REPO": "owner/skills", "SWARM_SKILLS_URL": self.src, "SWARM_SKILLS_DIR": self.cache}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        for k in ("SWARM_SKILLS_MAX_AGE", "SWARM_SKILL_MAX_CHARS"):
            os.environ.pop(k, None)
        self.env = os.environ

    def test_loads_a_skill_without_its_frontmatter_and_with_its_agent_prompts(self):
        sk = skills.load("demo")
        self.assertEqual(sk["name"], "demo")
        self.assertEqual(len(sk["sha"]), 10)
        self.assertFalse(sk["stale"])
        self.assertIn("SKILLBODY write the spec", sk["text"])
        self.assertIn("AGENTBODY explore", sk["text"])
        self.assertNotIn("description: d", sk["text"])
        self.assertTrue(sk["text"].startswith("SKILLBODY"))

    def test_bad_names_never_reach_the_filesystem(self):
        for name in ("../etc", "Demo", "", "a/b", "demo ", None, 7, "x" * 42):
            with self.assertRaises(skills.SkillError, msg=repr(name)):
                skills.load(name)

    def test_unknown_skill(self):
        with self.assertRaises(skills.SkillError) as c:
            skills.load("nope")
        self.assertIn("no such skill", str(c.exception))

    def test_a_symlink_out_of_the_cache_is_not_followed(self):
        outside = os.path.join(self.root, "secret.txt")
        with open(outside, "w") as f:
            f.write("TOPSECRET")
        shutil.rmtree(self.cache, ignore_errors=True)
        make_skills_repo(self.root, dict(FILES, **{".claude/skills/evil/SKILL.md": "->" + outside}), name="skills-src2")
        os.environ["SWARM_SKILLS_URL"] = os.path.join(self.root, "skills-src2")
        with self.assertRaises(skills.SkillError) as c:
            skills.load("evil")
        self.assertIn("no such skill", str(c.exception))

    def test_a_fresh_cache_is_not_fetched_again_until_it_ages(self):
        first = skills.load("demo")["sha"]
        with open(os.path.join(self.src, "extra.txt"), "w") as f:
            f.write("new")
        git(self.src, "add", "-A")
        git(self.src, "commit", "-q", "-m", "more")
        self.assertEqual(skills.load("demo")["sha"], first, "a cache younger than SWARM_SKILLS_MAX_AGE is used as it is")
        self.env["SWARM_SKILLS_MAX_AGE"] = "0"
        self.assertNotEqual(skills.load("demo")["sha"], first, "an aged cache is refreshed")

    def test_a_failed_refresh_uses_the_old_cache_and_says_so(self):
        skills.load("demo")
        self.env["SWARM_SKILLS_MAX_AGE"] = "0"
        shutil.rmtree(self.src)
        sk = skills.load("demo")
        self.assertTrue(sk["stale"])
        self.assertIn("SKILLBODY", sk["text"])

    def test_no_cache_and_no_source_is_an_error(self):
        shutil.rmtree(self.src)
        with self.assertRaises(skills.SkillError) as c:
            skills.load("demo")
        self.assertIn("unavailable", str(c.exception))

    def test_unset_repo_is_an_error(self):
        self.env["SWARM_SKILLS_REPO"] = ""
        with self.assertRaises(skills.SkillError) as c:
            skills.load("demo")
        self.assertIn("SWARM_SKILLS_REPO is not set", str(c.exception))

    def test_a_skill_over_the_size_limit_is_refused(self):
        self.env["SWARM_SKILL_MAX_CHARS"] = "300"
        with self.assertRaises(skills.SkillError) as c:
            skills.load("big")
        self.assertIn("SWARM_SKILL_MAX_CHARS", str(c.exception))
        self.assertTrue(skills.load("demo"))

    def test_cli_sync_and_show(self):
        self.assertEqual(skills.main(["--sync"]), 0)
        self.assertEqual(skills.main(["--show", "demo"]), 0)
        self.assertEqual(skills.main(["--show", "nope"]), 1)
        self.assertEqual(skills.main([]), 2)


if __name__ == "__main__":
    unittest.main()
