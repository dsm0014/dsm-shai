"""The full test, every 6 hours (spec 27): give Hermes a task that it can only solve with its model and its tools, and check the answer.

It uses hermes-tasks, the instance for delegated work; the owner's private chat is never used. With FULLTEST_MEMORY=on in
~/.config/dsm-shai/healing.env it also checks, once a day, that what Hermes is told can be found by Claude Code. That part is off until shared
memory is live, and it leaves one made-up fact a day in the memory."""
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import DAY, ROOT, read_json, run, setting, write_json

ASK = os.path.join(ROOT, ".claude", "skills", "ask-hermes", "ask_hermes.py")
WAIT = 15 * 60


def ask(*args, timeout=90):
    return run([sys.executable, ASK, *args], timeout)


def task(text, label):
    """(finished, answer or reason)"""
    code, out, err = ask("start", "--test", "--label", label, text)
    if code:
        return False, "the task could not be handed over: " + (err or out).strip()[-200:]
    job = out.strip()
    code, out, err = ask("wait", job, "--timeout", str(WAIT), timeout=WAIT + 300)
    if code in (6, 7):
        ask("stop", job)
        return False, "no answer after %d minutes" % (WAIT // 60) if code == 6 else "it stopped to ask for approval"
    code, out, err = ask("result", job)
    return code == 0, out if code == 0 else "the task failed: " + re.sub(r"\[/?[A-Z ]*HERMES DATA[^\]]*\]", "", out or err).strip()[-300:]


def full_test():
    from job import Skip
    nonce = secrets.token_hex(8)
    want = hashlib.sha256(nonce.encode()).hexdigest()[:12]
    began = time.monotonic()
    done, answer = task("Use your terminal tool to run exactly this command:\nprintf %%s %s | sha256sum\nThen reply with only the first 12 characters of its output." % nonce, "full test")
    if not done and "paused" in answer:
        raise Skip("hermes-tasks is paused")
    if not done:
        return False, "Full test: Hermes did not do the task. " + answer
    if want not in answer:
        return False, "Full test: Hermes answered, but the answer is wrong, so it did not use its tools properly"
    text = "Full test: Hermes did the task in %d s" % (time.monotonic() - began)
    if setting("FULLTEST_MEMORY") != "on":
        return True, text + ". Memory part: off until shared memory is live"
    if time.time() - read_json("fulltest-memory.json", {}).get("at", 0) < DAY:
        return True, text + ". Memory part: already passed today"
    found, why = memory_round_trip()
    if found:
        write_json("fulltest-memory.json", {"at": int(time.time())})
    return found, "%s. Memory part: %s" % (text, why)


def memory_round_trip():
    word = "test-" + secrets.token_hex(5)
    done, why = task("Remember this made-up fact for the daily self test of this server: the self-test word of %s is %s. Save it to your memory, then reply OK."
                     % (time.strftime("%Y-%m-%d"), word), "full test, memory")
    if not done:
        return False, why
    with open(os.path.join(common.CONF, "claude-memory.json"), encoding="utf-8") as f:
        conf = json.load(f)
    body = json.dumps({"query": "self-test word of " + time.strftime("%Y-%m-%d"), "limit": 10}).encode()
    end = time.time() + 10 * 60
    while time.time() < end:                             # saving is a job of the local model, in the background
        request = urllib.request.Request(conf["url"].rstrip("/") + "/api/v1/search/find", data=body, method="POST",
                                         headers={"Authorization": "Bearer " + conf["api_key"], "Content-Type": "application/json"})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=60) as r:
            if word in r.read().decode("utf-8", "replace"):
                return True, "a fact told to Hermes was found from the Claude side"
        time.sleep(20)
    return False, "a fact told to Hermes was not found from the Claude side within 10 minutes"
