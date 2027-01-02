"""GPU and model exporter (spec 06, nvidia-smi fallback; DCGM is not used on this WSL2 host).

Reads GPU state with nvidia-smi and the state of the llama.cpp servers, and serves Prometheus text on :9400.
Stdlib only, so it runs in the LiteLLM image, which already has python3 and is pinned by digest.
"""
import http.server
import json
import os
import subprocess
import threading
import time
import urllib.request

SERVERS = os.environ.get("MODEL_SERVERS", "chat=http://chat.llamacpp.svc:8080 embed=http://embed.llamacpp.svc:8080")
INTERVAL = float(os.environ.get("SCRAPE_INTERVAL", "15"))
GPU_FIELDS = "memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw"

_lock = threading.Lock()
_text = "# exporter starting\n"


def gpu_lines():
    out = subprocess.run(
        ["nvidia-smi", f"--query-gpu={GPU_FIELDS}", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=30,
    )
    if out.returncode != 0:
        return ["gpu_up 0"]
    lines = ["gpu_up 1"]
    for i, row in enumerate(out.stdout.strip().splitlines()):
        used, total, util, temp, power = [x.strip() for x in row.split(",")]
        lab = f'gpu="{i}"'
        lines += [
            f"gpu_memory_used_mib{{{lab}}} {used}",
            f"gpu_memory_total_mib{{{lab}}} {total}",
            f"gpu_utilization_percent{{{lab}}} {util}",
            f"gpu_temperature_celsius{{{lab}}} {temp}",
            f"gpu_power_watts{{{lab}}} {power}",
        ]
    return lines


def model_lines():
    """Only GET /props: it does not wake a sleeping model. /slots does."""
    lines = []
    for name, url in (pair.split("=", 1) for pair in SERVERS.split()):
        try:
            with urllib.request.urlopen(url + "/props", timeout=10) as r:
                loaded = not json.load(r).get("is_sleeping", False)
        except Exception:
            lines.append(f'model_server_up{{server="{name}"}} 0')
            continue
        lines += [f'model_server_up{{server="{name}"}} 1', f'model_loaded{{server="{name}"}} {int(loaded)}']
    return lines


def collect_loop():
    global _text
    while True:
        lines = []
        for fn in (gpu_lines, model_lines):
            try:
                lines += fn()
            except Exception as exc:  # keep serving even if one source fails
                lines.append(f'exporter_error{{source="{fn.__name__}"}} 1')
        with _lock:
            _text = "\n".join(lines) + "\n"
        time.sleep(INTERVAL)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/metrics", "/metrics/"):
            self.send_response(404)
            self.end_headers()
            return
        with _lock:
            body = _text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=collect_loop, daemon=True).start()
    http.server.ThreadingHTTPServer(("0.0.0.0", 9400), Handler).serve_forever()
