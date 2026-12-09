"""Pick the next swarm-eligible task from a task list (spec 14). A script picks, never a model.
Eligible: an unstarted `- [ ]` item carrying the marker `[swarm]`, with a backtick file list, outside the excluded headings,
not marked `[needs-owner]`. `[swarm-deploy]` additionally allows manifests and mesh or egress config. `[swarm-skill]` and
`[swarm-skill:<name>]` (spec 19) are eligible the same way and go straight to Haiku; the name picks a skill from the skills repo."""
import re
# Every task marker, in one place so the picker, the maintainer and the lint agree. Group 1 is the skill name, if any.
MARKER = r"\[swarm(?:-deploy|-skill(?::([a-z0-9][a-z0-9-]{0,40}))?)?\]"

EXCLUDED_HEADINGS = ("needs you at the machine", "proposed, not decided", "not planned")
PATH_RE = re.compile(r"`([A-Za-z0-9_.][A-Za-z0-9_./-]*)`")
NEVER_WORKER_PATHS = (".specter/tasklist.md",)
BARE_NAMES = ("Makefile", "Dockerfile", "LICENSE")


def paths_in(text):
    """Backtick tokens that look like repo paths: contain a slash or a file extension, no wildcard or space."""
    out = []
    for m in PATH_RE.findall(text):
        if m.startswith(("http", "make", "git ")):
            continue
        if m.endswith("/"):
            continue  # a directory is not a file the worker can write (a trailing slash crashed the run on open(), 2026-12-08)
        if ("/" in m or m in BARE_NAMES or re.search(r"\.[A-Za-z0-9]{1,5}$", m)) and ".." not in m.split("/") and not m.startswith("/"):
            if m not in out and m not in NEVER_WORKER_PATHS:
                out.append(m)
    return out


def pick(markdown, skip=()):
    """Return {"line": n, "text": str, "files": [...], "deploy": bool} for the first eligible task, plus skipped reasons.
    Result: (task or None, [(line_no, reason), ...])."""
    skipped, excluded_level = [], None
    for n, line in enumerate(markdown.splitlines(), 1):
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line.lstrip("#").strip().lower()
            if excluded_level is not None and level <= excluded_level:
                excluded_level = None  # a heading at the same or a higher level ends the excluded section
            if excluded_level is None and any(h in title for h in EXCLUDED_HEADINGS):
                excluded_level = level
            continue
        m = re.match(r"^\s*- \[(.)\] (.*)$", line)
        if not m:
            continue
        state, body = m.groups()
        if "[swarm" not in body:
            continue
        if state != " ":
            skipped.append((n, "not unstarted")); continue
        if body in skip:
            continue  # refused by the caller this run (forbidden path, deploy-class, too many files)
        if excluded_level is not None:
            skipped.append((n, "excluded heading")); continue
        # the owner-only marker is a tag before the item's bold title; the same words inside a description do not count
        if "[needs-owner]" in body.split("**", 1)[0]:
            skipped.append((n, "needs-owner")); continue
        marker = re.search(MARKER, body)
        if not marker:
            skipped.append((n, "bad marker")); continue
        files = paths_in(body)
        if not files:
            skipped.append((n, "no file list")); continue
        skill_task = marker.group(0).startswith("[swarm-skill")
        return ({"line": n, "text": body, "files": files, "deploy": "[swarm-deploy]" in body, "haiku_only": skill_task,
                 "skill": marker.group(1) if skill_task else None}, skipped)
    return (None, skipped)
