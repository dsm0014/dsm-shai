"""Non-LLM verifiers (spec 13). Only a verifier result counts as step success. Each takes (text, ctx) and returns (ok, why).
A step's `verify` list in the plan may only name verifiers from this table; the task file sets the defaults and the minimum."""
import json, re

SECRET_RES = [re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), re.compile(r"github[_]pat[_][A-Za-z0-9_]{20,}"), re.compile(r"sk-ant[-][A-Za-z0-9_-]{10,}")]


def v_nonempty(text, ctx):
    return (len(text.strip()) > 0, "empty output")


def v_min_chars(text, ctx):
    n = int(ctx.get("min_chars", 40))
    return (len(text.strip()) >= n, "shorter than %d chars" % n)


def v_max_chars(text, ctx):
    n = int(ctx.get("max_chars", 8000))
    return (len(text) <= n, "longer than %d chars" % n)


def v_json(text, ctx):
    try:
        json.loads(text[text.index("{"):text.rindex("}") + 1])
        return (True, "")
    except ValueError:
        return (False, "no parseable JSON object")


def v_no_secrets(text, ctx):
    return (not any(r.search(text) for r in SECRET_RES), "looks like it contains a credential")


def v_cites_inputs(text, ctx):
    """A summary must mention each input it was given (by path or id), which catches off-topic output."""
    missing = [i for i in ctx.get("input_ids", []) if i not in text and i.rsplit("/", 1)[-1] not in text]  # a file name alone is a citation
    return (not missing, "does not mention input %s" % ",".join(missing[:3]))


def v_diff_allowed(text, ctx):
    """A unified diff may only touch allowed_paths and stay under max_diff_lines changed lines."""
    allowed = [p.rstrip("/") for p in ctx.get("allowed_paths", [])]
    files = re.findall(r"^\+\+\+ b/(\S+)", text, re.M) + re.findall(r"^--- a/(\S+)", text, re.M)
    if not files or re.search(r"^(\+\+\+|---) /dev/null", text, re.M) and not re.search(r"^(\+\+\+ b/|--- a/)", text, re.M):
        return (False, "no diff headers")
    for f in files:
        if ".." in f.split("/") or not any(f == a or f.startswith(a + "/") for a in allowed):
            return (False, "path outside allowed_paths: %s" % f)
    changed = sum(1 for l in text.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---")))
    return (changed <= int(ctx.get("max_diff_lines", 200)), "diff over the line cap")


def v_keeps_size(text, ctx):
    """A whole-file answer must keep most of the original's size; a snippet or a cut-down file fails and is retried, then escalated."""
    orig = ctx.get("orig_len")
    if not orig:
        return (True, "")
    import re as _re
    m = _re.search(r"^```[^\n]*\n", text, _re.M)
    end = text.rfind("\n```")
    body = text[m.end():end] if m and end >= m.end() - 1 else ""
    keep = int(ctx.get("min_keep_pct", 70))
    pct = len(body) * 100 // max(1, int(orig))
    if pct < keep:
        return (False, "returned %d%% of the file's size (need %d%%); return the WHOLE file, every unchanged line included" % (pct, keep))
    old = ctx.get("orig_text")
    if old and not ctx.get("allow_heading_change"):  # the live review of a swarm PR caught a dropped top-level heading: every markdown heading must survive
        lines = set(body.splitlines())
        lost = [l for l in old.splitlines() if _re.match(r"^#{1,6} \S", l) and l not in lines]
        if lost:
            return (False, "dropped heading %r; copy every unchanged line, headings included" % lost[0][:60])
    return (True, "")


def v_file_block(text, ctx):
    """A file-writing step must answer with one fenced block holding the whole new file."""
    import re as _re
    m = _re.search(r"^```[^\n]*\n", text, _re.M)
    end = text.rfind("\n```")
    body = text[m.end():end] if m and end >= m.end() - 1 else ""
    if not body.strip():
        return (False, "no fenced file block")
    # Qwen 3.8 with thinking off sometimes writes the file twice (2 of 26 replayed steps): a second opening fence or a stray </think> in the body
    old = set((ctx.get("orig_text") or "").splitlines())
    if any((l.startswith("```file") or l.strip() == "</think>") and l not in old for l in body.splitlines()):
        return (False, "the reply holds more than one copy of the file; return it once, in one fenced block")
    return (len(body.splitlines()) <= int(ctx.get("max_file_lines", 2000)), "file block too long")


TABLE = {"file_block": v_file_block, "keeps_size": v_keeps_size, "nonempty": v_nonempty, "min_chars": v_min_chars, "max_chars": v_max_chars, "json": v_json,
         "no_secrets": v_no_secrets, "cites_inputs": v_cites_inputs, "diff_allowed": v_diff_allowed}
DEFAULT = ["nonempty", "no_secrets"]


def run(names, text, ctx):
    """Return (ok, why). Unknown verifier names fail closed."""
    for n in list(dict.fromkeys(DEFAULT + list(names))):
        fn = TABLE.get(n)
        if fn is None:
            return (False, "unknown verifier %s" % n)
        ok, why = fn(text, ctx)
        if not ok:
            return (False, "%s: %s" % (n, why))
    return (True, "")
