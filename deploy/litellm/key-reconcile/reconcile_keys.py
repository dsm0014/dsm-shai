"""Reconcile LiteLLM virtual-key model allowlists from Git (declarative intent, imperative apply).

LiteLLM keeps a key's `models` allowlist in Postgres, so Git cannot hold it directly. This job reads the desired
allowlists from keys.json (a ConfigMap built from Git) and applies each one with POST /key/update. It is idempotent:
running it again with the same file changes nothing. It never creates keys (that is a one-time /key/generate) and it
never prints the master key.

Environment:
  LITELLM_MASTER_KEY  master key, from the litellm-secrets Secret (never logged)
  LITELLM_URL         default http://litellm.litellm.svc:4000
  KEYS_FILE           default /opt/key-reconcile/keys.json

Exit 0 when every key is in the desired state; 1 otherwise (each failure is printed, the rest still apply).
Retries: 3 attempts, sleeping 5 s after each transient failure (connection errors, 429, 5xx). Other statuses fail at once.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ATTEMPTS = 3
RETRY_SLEEP = 5
ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,62}$")


class ConfigError(Exception):
    pass


class ApplyError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def load_desired(path):
    """Return [(key_alias, [model, ...])] from keys.json, validating names so they cannot inject JSON or paths."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or not isinstance(doc.get("keys"), list) or not doc["keys"]:
        raise ConfigError("keys.json needs a non-empty \"keys\" list")
    desired, seen = [], set()
    for entry in doc["keys"]:
        alias = entry.get("key_alias") if isinstance(entry, dict) else None
        models = entry.get("models") if isinstance(entry, dict) else None
        if not isinstance(alias, str) or not ALIAS_RE.match(alias):
            raise ConfigError("bad key_alias: %r" % (alias,))
        if alias in seen:
            raise ConfigError("duplicate key_alias: %s" % alias)
        if not isinstance(models, list) or not models:
            raise ConfigError("%s: models must be a non-empty list" % alias)
        for m in models:
            if not isinstance(m, str) or not MODEL_RE.match(m):
                raise ConfigError("%s: bad model name %r" % (alias, m))
        seen.add(alias)
        desired.append((alias, sorted(set(models))))
    return desired


def update_body(alias, models):
    """The /key/update request body. Pure, so it can be tested without a gateway."""
    return {"key_alias": alias, "models": models}


def _request(url, key, body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": "Bearer " + key}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise ApplyError("HTTP %d" % e.code, e.code)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ApplyError("unreachable: %s" % type(e).__name__)


def with_retries(fn, sleep=time.sleep):
    """Run fn; on a transient ApplyError sleep RETRY_SLEEP and try again, up to ATTEMPTS times."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return fn()
        except ApplyError as e:
            transient = e.code is None or e.code == 429 or e.code >= 500
            if attempt == ATTEMPTS or not transient:
                raise
            sleep(RETRY_SLEEP)


def wait_for_gateway(base, key, sleep=time.sleep):
    with_retries(lambda: _request(base + "/health/liveliness", key), sleep=sleep)


def apply_key(base, key, alias, models, sleep=time.sleep):
    body = update_body(alias, models)
    return with_retries(lambda: _request(base + "/key/update", key, body), sleep=sleep)


def main(environ=os.environ, out=sys.stdout, err=sys.stderr, sleep=time.sleep):
    key = environ.get("LITELLM_MASTER_KEY", "")
    base = environ.get("LITELLM_URL", "http://litellm.litellm.svc:4000").rstrip("/")
    path = environ.get("KEYS_FILE", "/opt/key-reconcile/keys.json")
    if not key:
        print("LITELLM_MASTER_KEY is not set", file=err)
        return 1
    try:
        desired = load_desired(path)
    except (ConfigError, OSError, ValueError) as e:
        print("config error: %s" % e, file=err)
        return 1
    try:
        wait_for_gateway(base, key, sleep=sleep)
    except ApplyError as e:
        print("gateway not reachable: %s" % e, file=err)
        return 1
    failed = 0
    for alias, models in desired:
        try:
            apply_key(base, key, alias, models, sleep=sleep)
            print("ok    %s models=%s" % (alias, ",".join(models)), file=out)
        except ApplyError as e:
            failed += 1
            hint = " (unknown key? create it once with /key/generate)" if e.code == 404 else ""
            print("FAIL  %s: %s%s" % (alias, e, hint), file=err)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
