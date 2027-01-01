"""Shared pieces of the healing scripts (spec 27): paths, settings, commands, state files, messages. Standard library only, no model."""
import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE = os.environ.get("STATUS_DIR", os.path.expanduser("~/.local/state/dsm-shai"))
CONF = os.environ.get("DSM_CONF_DIR", os.path.expanduser("~/.config/dsm-shai"))
NOTIFY = os.environ.get("NOTIFY", os.path.join(ROOT, "scripts", "notify.sh"))
HOUR, DAY = 3600, 86400


def path(name):
    return os.path.join(STATE, name)


def run(args, timeout=30, stdin=None):
    """(exit code, stdout, stderr). A command that is missing or too slow is an exit code too: 127 or 124."""
    try:
        done = subprocess.run(args, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL, capture_output=True,
                              text=True, errors="replace", timeout=timeout)
        return done.returncode, done.stdout, done.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "no answer in %d s" % timeout
    except OSError as e:
        return 127, "", type(e).__name__


def setting(name, default=""):
    """One KEY=value from ~/.config/dsm-shai/healing.env. The environment does not override it: one place decides."""
    with contextlib.suppress(OSError), open(os.path.join(CONF, "healing.env"), encoding="utf-8") as f:
        for line in f:
            key, _, value = line.strip().partition("=")
            if key == name:
                return value.strip().strip("\"'")
    return default


def read_json(name, default):
    try:
        with open(path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(name, data):
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    tmp = path(name) + ".tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path(name))


def append_jsonl(name, **entry):
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    line = (json.dumps(dict(at=int(time.time()), **entry), sort_keys=True) + "\n").encode()
    fd = os.open(path(name), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def read_jsonl(name, since=0):
    rows = []
    with contextlib.suppress(OSError), open(path(name), encoding="utf-8") as f:
        for line in f:
            with contextlib.suppress(ValueError):
                row = json.loads(line)
                if isinstance(row, dict) and row.get("at", 0) >= since:
                    rows.append(row)
    return rows


@contextlib.contextmanager
def lock(name, wait=0):
    """Yield True when this process holds the lock, False when somebody else does."""
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    with open(path(name + ".lock"), "w") as f:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(1)
        yield True


SECRET_RE = re.compile(r"gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{16,}|\b\d{8,10}:[\w-]{30,}|eyJ[\w-]{10,}\.[\w.-]{10,}"
                       r"|(?i:bearer|token|password|secret|api[_-]?key)[\"']?\s*[=:]\s*[\"']?[^\s\"',;]{6,}"
                       r"|[\w.+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}\b|[\w.-]+\.ts\.net|AGE-SECRET-KEY-\w+")


def redact(text):
    return SECRET_RE.sub("[removed]", str(text))


def notify(level, title, body=""):
    """"sent", "not configured" or "failed"."""
    code, out, _ = run(["bash", NOTIFY, level, redact(title), redact(body)], timeout=90)
    if code:
        return "failed"
    return "not configured" if "not configured" in out else "sent"


def age_text(seconds):
    seconds = max(0, int(seconds))
    if seconds < 2 * HOUR:
        return "%d min" % (seconds // 60)
    return "%d h" % (seconds // HOUR) if seconds < 3 * DAY else "%d days" % (seconds // DAY)


def log(text):
    print(redact(text), flush=True)


def fail(text):
    print(redact(text), file=sys.stderr, flush=True)
    return 1
