#!/usr/bin/env python3
# Spec 17 live smoke test, run inside the realm container with stdlib only (make realm-test). GET /api/health must answer 200,
# and an unknown verb must be refused with 400 (there is no command token). The verb is deliberately not a real one: even if
# the server wrongly accepted it, the executor would refuse an unknown verb and nothing would run.
import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8080"


def main():
    with urllib.request.urlopen(BASE + "/api/health", timeout=5) as r:
        print("health", r.status)
        if r.status != 200:
            return 1
    body = json.dumps({"verb": "realm-smoke-test", "repo": "dsm0014/dsm-shai"}).encode()
    req = urllib.request.Request(
        BASE + "/api/command", data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        urllib.request.urlopen(req, timeout=5)
    except urllib.error.HTTPError as e:
        print("unknown verb", e.code)
        return 0 if e.code == 400 else 1
    print("FAIL: unknown verb accepted")
    return 1


if __name__ == "__main__":
    sys.exit(main())
