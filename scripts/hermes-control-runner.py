#!/usr/bin/env python3
"""The host's end of the emergency-command channel (spec 26). Runs as the user service hermes-control.

It opens one `kubectl exec` into the hermes-next pod and reads request lines. Everything that comes back is untrusted: the pod (or a
model in it that was tricked) can only name one of six fixed words, and this script alone decides what a word does. No text from the pod
ever reaches a shell, a path or an argument.

  word      script                        supplied by
  status    scripts/control/status.sh     spec 26
  undo      scripts/control/undo.sh       spec 26; opens a revert pull request, never merges
  gpu-off   scripts/control/gpu-off.sh    spec 26 wrapper around scripts/gpu.sh (spec 25)
  gpu-on    scripts/control/gpu-on.sh     same
  fix       scripts/control/fix.sh        spec 26 wrapper around scripts/heal.sh (spec 27)
  pause     scripts/control/pause.sh      spec 26 wrapper around scripts/pause-all.sh (spec 27)

Contract of a script: no arguments, no stdin; stdout (up to 3000 characters) is the reply; exit 0 = done, 3 = not available yet, anything
else = failed. After 20 s the owner is told that it is still running, and the result follows through scripts/notify.sh. It is killed
after 15 minutes. One script runs at a time; /status may run beside another. Every request is logged, without its output.
"""
import collections
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get("CONTROL_SCRIPTS", os.path.join(ROOT, "scripts", "control"))
NOTIFY = os.environ.get("CONTROL_NOTIFY", os.path.join(ROOT, "scripts", "notify.sh"))
STATE = os.environ.get("STATUS_DIR", os.path.expanduser("~/.local/state/dsm-shai"))
CONNECT = ["kubectl", "-n", "hermes", "exec", "-i", "deploy/hermes-next", "-c", "hermes", "--",
           "python3", "-I", "/opt/dsm-control/relay.py"]
WORDS = ("status", "fix", "gpu-off", "gpu-on", "pause", "undo")
# word -> (at most this many, in this many seconds). A tricked model could write words too; this bounds the nuisance.
LIMITS = {"status": (12, 60), "fix": (3, 600), "gpu-off": (6, 600), "gpu-on": (6, 600), "pause": (6, 600), "undo": (2, 3600)}
ID_RE = re.compile(r"^[0-9a-f]{32}$")
REPLY_AFTER, KILL_AFTER, MAX_REPLY, MAX_LINE = 20, 900, 3000, 200
SAFE_ENV = ("PATH", "HOME", "USER", "LANG", "KUBECONFIG", "XDG_RUNTIME_DIR", "STATUS_DIR")


def parse_request(line):
    """One untrusted line -> (id, word), or None for anything that is not exactly one known word with a well-formed id."""
    if len(line) > MAX_LINE:
        return None
    try:
        doc = json.loads(line)
    except ValueError:
        return None
    if not isinstance(doc, dict) or set(doc) != {"id", "word"}:
        return None
    request_id, word = doc["id"], doc["word"]
    if not isinstance(request_id, str) or not ID_RE.match(request_id) or word not in WORDS:
        return None
    return request_id, word


class Runner:
    def __init__(self, send, clock=time.monotonic):
        self.send, self.clock = send, clock
        self.recent = collections.defaultdict(collections.deque)
        self.seen = collections.deque(maxlen=500)
        self.acting = threading.Lock()

    def refused(self, word):
        """A reason not to run it now, or None. Counts the request when it may run."""
        count, window = LIMITS[word]
        times, now = self.recent[word], self.clock()
        while times and now - times[0] > window:
            times.popleft()
        if len(times) >= count:
            return "Refused: /%s was asked %d times in %d minutes." % (word.replace("-", " "), count, max(1, window // 60))
        times.append(now)
        return None

    def handle(self, line):
        request = parse_request(line)
        if request is None:
            log("dropped", "invalid")
            return None
        request_id, word = request
        if request_id in self.seen:
            log("dropped", "repeated")
            return None
        self.seen.append(request_id)
        reason = self.refused(word)
        if reason:
            log("refused", word)
            self.send(request_id, reason)
            return None
        thread = threading.Thread(target=self.run, args=(request_id, word), daemon=True)
        thread.start()
        return thread

    def run(self, request_id, word):
        if word != "status" and not self.acting.acquire(blocking=False):
            log("refused", word + " (busy)")
            self.send(request_id, "Another command is still running. Try again when it has finished.")
            return
        try:
            self.execute(request_id, word)
        finally:
            if word != "status":
                self.acting.release()

    def execute(self, request_id, word):
        script = os.path.join(SCRIPTS, word + ".sh")
        if not os.path.isfile(script):
            log("missing", word)
            self.send(request_id, "/%s is not available yet." % word.replace("-", " "))
            return
        env = {k: os.environ[k] for k in SAFE_ENV if k in os.environ}
        process = subprocess.Popen(["bash", script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   env=env, cwd="/", start_new_session=True, text=True, errors="replace")
        answered = False
        try:
            output, _ = process.communicate(timeout=REPLY_AFTER)
        except subprocess.TimeoutExpired:
            answered = True
            self.send(request_id, "Still working. The result follows as a separate message.")
            try:
                output, _ = process.communicate(timeout=KILL_AFTER - REPLY_AFTER)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                output, _ = process.communicate()
                output += "\n(stopped after %d minutes)" % (KILL_AFTER // 60)
        state = {0: "done", 3: "not available yet"}.get(process.returncode, "FAILED")
        log(state, word)
        text = output.strip()[:MAX_REPLY] or state
        if state == "FAILED":
            text = "FAILED (exit %d)\n%s" % (process.returncode, text)
        if answered:
            self.tell("info" if state != "FAILED" else "warn", "/%s: %s" % (word.replace("-", " "), state), text)
        else:
            self.send(request_id, text)
            if word != "status" and state == "done":  # so a command that the owner did not type is noticed
                self.tell("info", "/%s was run" % word.replace("-", " "), "")

    def tell(self, level, title, body):
        if os.path.isfile(NOTIFY):
            subprocess.run(["bash", NOTIFY, level, title, body], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=90)


def log(outcome, what):
    print("%s: %s" % (outcome, what), flush=True)
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    with open(os.path.join(STATE, "control.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "outcome": outcome, "word": what}) + "\n")


def serve(connect):
    """One connection, until it ends. Returns the exit code of kubectl."""
    process = subprocess.Popen(connect, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace", bufsize=1)
    lock = threading.Lock()

    def send(request_id, text):
        with lock:
            try:
                process.stdin.write(json.dumps({"id": request_id, "text": text}) + "\n")
                process.stdin.flush()
            except (OSError, ValueError):
                pass  # the pod went away; the log has the outcome
    runner = Runner(send)
    while line := process.stdout.readline(4096):
        runner.handle(line)
    process.stdin.close()
    return process.wait()


def main():
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    lock = open(os.path.join(STATE, "control.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another runner is already active", file=sys.stderr)
        return 1
    while True:
        code = serve(CONNECT)
        print("connection ended (exit %s); trying again in 10 s" % code, flush=True)
        time.sleep(10)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    sys.exit(main())
