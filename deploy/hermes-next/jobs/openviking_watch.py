#!/usr/bin/env python3
"""No-agent cron job: one line when OpenViking does not answer, nothing when it does (empty output is not delivered).

The 0.23.1 job (deploy/hermes/jobs/openviking-watch) also counted "MCP server parked" log lines. Hermes 1.x reconnects a parked server when
one of its tools is next used, so only the health check is carried over.
"""
import os
import sys
import urllib.request

URL = os.environ.get("OV_WATCH_HEALTH", "http://openviking.openviking.svc:1933/health")


def problem(url=URL, timeout=10):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return None if resp.status == 200 else "OpenViking health returned HTTP %d" % resp.status
    except Exception as exc:  # any failure to reach it is the signal
        return "OpenViking does not answer: %s: %s" % (type(exc).__name__, str(exc)[:120])


if __name__ == "__main__":
    line = problem()
    if line:
        print(line)
    sys.exit(0)
