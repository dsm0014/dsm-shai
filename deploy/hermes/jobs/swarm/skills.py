"""Skill tasks (spec 19): the owner's Claude Code skills (the claude-specter repo) as instructions for Haiku.

Haiku runs with no tools (spec 12), and a skill such as /do-spec is a procedure that uses Bash, git worktrees and subagents. So a skill
is never run: its text is read, delimited and handed to Haiku as instructions for the content it produces, while this engine stays
the only actor (it clones, branches, applies, commits and opens the pull request).

The skills repo (SWARM_SKILLS_REPO, for example dsm0014/claude-specter; unset means skill tasks are refused) is fetched read-only into a
cache under SWARM_SKILLS_DIR with the pod's existing git credentials, shallow, and refreshed when older than SWARM_SKILLS_MAX_AGE
seconds. If a refresh fails the cache is used; with no cache the task is refused. Only `.claude/skills/<name>/SKILL.md` and
`.claude/agents/specter/<name>/*.md` are ever read, and the name must match NAME_RE, so nothing outside those folders is reachable.

    python3 skills.py --sync            refresh the cache now and print the commit
    python3 skills.py --show <name>     print the size and commit of one skill's text (not the text)
"""
import os, re, shutil, subprocess, sys, time

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
FRONTMATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)


class SkillError(Exception):
    pass


def _int(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


def settings():
    repo = os.environ.get("SWARM_SKILLS_REPO", "").strip()
    return {"repo": repo,
            "dir": os.environ.get("SWARM_SKILLS_DIR") or "/opt/data/specter-skills",
            "url": os.environ.get("SWARM_SKILLS_URL") or ("https://github.com/%s.git" % repo if repo else ""),
            "max_age": _int("SWARM_SKILLS_MAX_AGE", 3600),
            "max_chars": _int("SWARM_SKILL_MAX_CHARS", 12000)}


def _git(*args, cwd=None):
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=180)
    except (subprocess.SubprocessError, OSError) as e:
        raise SkillError("git %s failed: %s" % (args[0], type(e).__name__))
    if p.returncode != 0:
        raise SkillError("git %s failed: %s" % (args[0], (p.stderr.strip() or "exit %d" % p.returncode)[:160]))
    return p.stdout.strip()


def _head(d):
    return _git("rev-parse", "--short=10", "HEAD", cwd=d)


def ensure(force=False):
    """Make sure the cache holds a recent copy of the skills repo. Returns (commit, stale): stale is True when a refresh failed and the
    older cache is used. Raises SkillError when there is no source or no usable cache."""
    s = settings()
    if not s["repo"]:
        raise SkillError("SWARM_SKILLS_REPO is not set")
    d = s["dir"]
    stamp = os.path.join(d, ".synced")
    cached = os.path.isdir(os.path.join(d, ".git"))
    if cached and not force:
        try:
            if time.time() - os.path.getmtime(stamp) < s["max_age"]:
                return _head(d), False
        except OSError:
            pass
    try:
        if cached:
            _git("fetch", "--quiet", "--depth", "1", "origin", cwd=d)
            _git("reset", "--quiet", "--hard", "FETCH_HEAD", cwd=d)
        else:
            shutil.rmtree(d, ignore_errors=True)  # a half-made clone from an earlier failure
            os.makedirs(os.path.dirname(d.rstrip("/")) or ".", exist_ok=True)
            _git("clone", "--quiet", "--depth", "1", s["url"], d)
        with open(stamp, "w") as f:
            f.write(str(int(time.time())))
        return _head(d), False
    except (SkillError, OSError) as e:
        if cached:
            return _head(d), True
        raise SkillError("skills source unavailable: %s" % e)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return FRONTMATTER.sub("", f.read(), count=1).strip()
    except (OSError, UnicodeDecodeError) as e:
        raise SkillError("cannot read %s: %s" % (os.path.basename(path), type(e).__name__))


def load(name):
    """{"name", "sha", "stale", "text"} for one skill: its SKILL.md and, if present, its fan-out agent prompts. Raises SkillError."""
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise SkillError("bad skill name")
    s = settings()
    sha, stale = ensure()
    root = os.path.realpath(s["dir"])
    skill = os.path.realpath(os.path.join(root, ".claude", "skills", name, "SKILL.md"))
    if not skill.startswith(root + os.sep) or not os.path.isfile(skill):
        raise SkillError("no such skill: %s" % name)
    parts = [_read(skill)]
    agents = os.path.realpath(os.path.join(root, ".claude", "agents", "specter", name))
    if agents.startswith(root + os.sep) and os.path.isdir(agents):
        for f in sorted(os.listdir(agents)):
            if f.endswith(".md") and NAME_RE.match(f[:-3]):
                parts.append("Fan-out agent prompt `%s` (the engine does the fan-out; use it as guidance for the content):\n%s" % (f, _read(os.path.join(agents, f))))
    text = "\n\n".join(parts)
    if len(text) > s["max_chars"]:
        raise SkillError("skill %s is %d characters, over SWARM_SKILL_MAX_CHARS (%d)" % (name, len(text), s["max_chars"]))
    return {"name": name, "sha": sha, "stale": stale, "text": text}


def main(argv):
    try:
        if argv[:1] == ["--sync"]:
            sha, stale = ensure(force=True)
            print("skills synced at %s%s" % (sha, " (stale: refresh failed)" if stale else ""))
            return 0
        if len(argv) == 2 and argv[0] == "--show":
            sk = load(argv[1])
            print("%s at %s: %d characters%s" % (sk["name"], sk["sha"], len(sk["text"]), " (stale cache)" if sk["stale"] else ""))
            return 0
    except SkillError as e:
        print("skills: %s" % e, file=sys.stderr)
        return 1
    print(__doc__.strip().splitlines()[-2], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
