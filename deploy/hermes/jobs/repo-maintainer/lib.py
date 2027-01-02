"""Shared helpers of the repo maintainer: redaction, the date, and the small config reader. Standard library only (the image has
no PyYAML). Moved here from the swarm engine when that was removed (spec 28 step 2)."""
import datetime, json, os, re

TOKEN_RES = [re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), re.compile(r"github[_]pat[_][A-Za-z0-9_]{20,}"),
             re.compile(r"sk-[A-Za-z0-9_-]{20,}")]


def redact(text):
    for r in TOKEN_RES:
        text = r.sub("[REDACTED]", text)
    return text


def today():
    return os.environ.get("SWARM_TODAY") or datetime.date.today().isoformat()


# ---- a restricted YAML subset: `key: value`, block lists (`- item`), values that are JSON (flow lists and maps) or plain scalars
def _scalar(v):
    v = v.strip()
    if v == "":
        return ""
    try:
        return json.loads(v)
    except ValueError:
        pass
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v


def load_task(path):
    """Parse a config file. Only top-level keys, block lists of scalars, and JSON flow values are supported."""
    out, key = {}, None
    with open(path) as fh:
        text = fh.read()
    for raw in text.splitlines():
        line = re.split(r"\s{2,}#", raw)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        if line.lstrip().startswith("- ") and key is not None and line.startswith((" ", "-")):
            if not isinstance(out.get(key), list):
                out[key] = []
            out[key].append(_scalar(line.lstrip()[2:]))
        elif ":" in line and not line.startswith(" "):
            key, _, val = line.partition(":")
            key = key.strip()
            out[key] = _scalar(val) if val.strip() else None
        elif line.startswith(" ") and ":" in line and key is not None:  # one level of nested map
            if not isinstance(out.get(key), dict):
                out[key] = {}
            k2, _, v2 = line.strip().partition(":")
            out[key][k2.strip()] = _scalar(v2)
        else:
            raise ValueError("unsupported task syntax: %r" % raw)
    for k, v in list(out.items()):
        if v is None:
            out[k] = []
    return out
