#!/usr/bin/env python3
"""The pod's end of the request channel (spec 26). Started BY THE HOST with `kubectl exec -i`; the pod cannot open this connection.

Writes one JSON line {"id", "word"} to stdout per request file, and reads lines {"id", "text"} from stdin as answers. It ends when the
host closes stdin. It does not judge the words: the host treats everything it reads here as untrusted.
"""
import json
import os
import re
import select
import sys
import time

CONTROL_DIR = os.environ.get("DSM_CONTROL_DIR", "/run/dsm-control")
ID_RE = re.compile(r"^[0-9a-f]{32}$")


def take_requests(folder):
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not ID_RE.match(name):
            continue
        try:
            with open(path, encoding="ascii", errors="replace") as f:
                word = f.read(32)
            os.remove(path)
        except OSError:
            continue  # withdrawn by the plugin in the meantime
        yield {"id": name, "word": word}


def give_answer(folder, line):
    try:
        doc = json.loads(line)
        request_id, text = doc["id"], str(doc["text"])
    except (ValueError, KeyError, TypeError):
        return
    if ID_RE.match(str(request_id)):
        tmp = os.path.join(folder, request_id + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, os.path.join(folder, request_id))


def main():
    requests, answers = os.path.join(CONTROL_DIR, "requests"), os.path.join(CONTROL_DIR, "answers")
    os.makedirs(requests, exist_ok=True)
    os.makedirs(answers, exist_ok=True)
    for name in os.listdir(requests):  # left from before this connection: too old to act on
        os.remove(os.path.join(requests, name))
    alive = os.path.join(CONTROL_DIR, "runner-alive")
    buffer = b""
    while True:
        with open(alive, "w", encoding="ascii") as f:
            f.write(str(int(time.time())))
        for request in take_requests(requests):
            print(json.dumps(request), flush=True)
        if select.select([0], [], [], 0.5)[0]:
            chunk = os.read(0, 65536)
            if not chunk:
                os.remove(alive)
                return 0
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                give_answer(answers, line)


if __name__ == "__main__":
    sys.exit(main())
