"""The one way to start Claude without a person (spec 27). Every automated Claude run on this PC goes through here.

  claude_run.py --kind repair|audit --purpose NAME --dir FOLDER [--model opus|sonnet] [--edit] [--minutes N] < prompt
  claude_run.py --today        how many of today's runs are used

The answer goes to stdout. Exit: 0 done, 1 Claude failed, 2 wrong use, 4 autonomous work is paused, 5 today's runs are used up.

Limits: CAP runs a day, at most AUDIT_MAX of them for audits, so that repairs always have one left. One run at a time. Claude gets file tools for
one folder and nothing else: no shell, no network, no cluster, no plugins, no memory, no CLAUDE.md. It uses the plan login; API keys in the
environment are not passed on. No flag that skips permission checks is used, and --bare is not, because it ignores the plan login.

claude-runs.jsonl records a start and an end of every run. claude-running.json names the running one, so that pause-all.sh can end it.
"""
import argparse
import json
import os
import secrets
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import append_jsonl, read_json, read_jsonl, write_json

CAP, AUDIT_MAX = 3, 2
MODELS = ("opus", "sonnet")
LEDGER = "claude-runs.jsonl"
DONE, FAILED, USAGE, PAUSED, CAPPED = 0, 1, 2, 4, 5


def midnight(now=None):
    return time.mktime(time.localtime(now or time.time())[:3] + (0, 0, 0, 0, 0, -1))


def used(now=None):
    """Today's runs: {"repair": n, "audit": n}. A run counts from its start, whether or not it worked."""
    rows = [r for r in read_jsonl(LEDGER, midnight(now)) if r.get("event") == "start"]
    return {k: sum(r.get("kind") == k for r in rows) for k in ("repair", "audit")}


def refusal(kind, now=None):
    if read_json("paused.json", None):
        return PAUSED, "autonomous work is paused"
    n = used(now)
    if sum(n.values()) >= CAP:
        return CAPPED, "all %d automated Claude runs of today are used" % CAP
    if kind == "audit" and n["audit"] >= AUDIT_MAX:
        return CAPPED, "the %d audit runs of today are used; the last one is kept for a repair" % AUDIT_MAX
    return DONE, ""


def command(model, edit):
    return [os.environ.get("CLAUDE_BIN", "claude"), "-p", "--restricted", "--safe-mode", "--strict-mcp-config", "--no-session-persistence",
            "--tools", "Read,Glob,Grep" + (",Edit,Write" if edit else ""), "--permission-mode", "acceptEdits" if edit else "dontAsk",
            "--output-format", "json", "--model", model, "--max-turns", "60"]


def environment():
    """Only what Claude needs. Leaves out API keys, tokens and everything that the caller happened to have set."""
    keep = {k: os.environ[k] for k in ("HOME", "USER", "LANG", "TMPDIR") if k in os.environ}
    return dict(keep, PATH="%s/.local/bin:/usr/local/bin:/usr/bin:/bin" % os.path.expanduser("~"), OPENVIKING_BYPASS_SESSION="1")


def start_ticks(pid):
    with open("/proc/%d/stat" % pid, encoding="ascii", errors="replace") as f:
        return f.read().rpartition(")")[2].split()[19]


def go(kind, purpose, prompt, folder, model="sonnet", edit=False, minutes=20):
    """(exit code, answer or reason)."""
    with common.lock("claude-run", wait=minutes * 60 if kind == "repair" else 60) as free:
        if not free:
            return CAPPED, "another automated Claude run is still working"
        code, why = refusal(kind)
        if code:
            append_jsonl(LEDGER, event="refused", kind=kind, purpose=purpose, why=why)
            return code, why
        run = secrets.token_hex(4)
        append_jsonl(LEDGER, event="start", id=run, kind=kind, purpose=purpose, model=model)
        began, doc, why = time.monotonic(), {}, ""
        try:
            p = subprocess.Popen(command(model, edit), cwd=folder, env=environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
            write_json("claude-running.json", {run: {"pid": p.pid, "start": start_ticks(p.pid)}})
            # A /pause between the check above and this line would have found no run to end.
            if read_json("paused.json", None):
                os.killpg(p.pid, signal.SIGTERM)
            try:
                out, err = p.communicate(prompt, timeout=minutes * 60)
                doc = json.loads(out) if out.strip() else {}
                if p.returncode or doc.get("is_error") or not doc.get("result"):
                    why = "%s: %s" % (doc.get("subtype") or "exit %s" % p.returncode, str(doc.get("result") or err.strip()[-300:] or "no answer"))
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.communicate()
                why = "stopped after %d minutes" % minutes
        except (OSError, ValueError) as e:
            why = "Claude did not start or answer (%s)" % type(e).__name__
        finally:
            write_json("claude-running.json", {})
            append_jsonl(LEDGER, event="end", id=run, kind=kind, purpose=purpose, ok=bool(doc) and not why, why=common.redact(why)[:300],
                         seconds=int(time.monotonic() - began), turns=doc.get("num_turns"), cost_usd=doc.get("total_cost_usd"),
                         denied=len(doc.get("permission_denials") or []))
        return (FAILED, why) if why else (DONE, doc["result"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--today", action="store_true")
    parser.add_argument("--kind", choices=("repair", "audit"))
    parser.add_argument("--purpose")
    parser.add_argument("--dir")
    parser.add_argument("--model", choices=MODELS, default="sonnet")
    parser.add_argument("--edit", action="store_true", help="Claude may also change files in the folder")
    parser.add_argument("--minutes", type=int, default=20)
    a = parser.parse_args()
    if a.today:
        n = used()
        print("%d of %d automated Claude runs used today (%d repair, %d audit)" % (sum(n.values()), CAP, n["repair"], n["audit"]))
        return DONE
    if not (a.kind and a.purpose and a.dir and os.path.isdir(a.dir)):
        parser.error("--kind, --purpose and an existing --dir are needed")
    code, text = go(a.kind, a.purpose, sys.stdin.read(), a.dir, a.model, a.edit, a.minutes)
    print(text, file=sys.stdout if code == DONE else sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
