"""Do two embedding servers give the same vectors? Run before pointing OpenViking at another server (spec 25): its stored vectors
stay valid only if they do. Standard library only; the texts are the repository's own documents and a few invented lines.

  python3 -I scripts/compare-embeddings.py OLD_URL NEW_URL [--old-model M] [--new-model M] [--min 0.9999]

Each URL is the part before /v1/embeddings. Checked for every text: cosine similarity, 768 dimensions, and length 1 (a server that
skips normalisation still has a perfect cosine, and would go unnoticed). Task prefixes: both servers must pass "search_query: " and
"search_document: " through as plain text. A server that added a prefix by itself would show up in the unprefixed texts, and the
control proves it: the same text with and without a prefix must differ. Exit 0 = same vectors, 1 = not, 2 = could not compare."""
import argparse, base64, glob, json, math, os, struct, sys, time, urllib.error, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("old"); ap.add_argument("new")
ap.add_argument("--old-model", default="nomic-embed-text:v1.5"); ap.add_argument("--new-model", default="embed")
ap.add_argument("--min", type=float, default=0.9999, help="lowest cosine similarity that counts as the same vector")
ap.add_argument("--dim", type=int, default=768)
a = ap.parse_args()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def embed(side, text, **more):
    url, model = (a.old, a.old_model) if side == "old" else (a.new, a.new_model)
    req = urllib.request.Request(url.rstrip("/") + "/v1/embeddings", json.dumps({"model": model, "input": text, **more}).encode(), {"Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req, timeout=120))["data"]
    vecs = [d["embedding"] for d in sorted(data, key=lambda d: d["index"])]
    vecs = [list(struct.unpack("<%df" % (len(b := base64.b64decode(v)) // 4), b)) if isinstance(v, str) else v for v in vecs]
    return vecs if isinstance(text, list) else vecs[0]

norm = lambda v: math.sqrt(sum(x * x for x in v))
cos = lambda x, y: sum(p * q for p, q in zip(x, y)) / (norm(x) * norm(y))

base = ["hi", "The plate is TRL-4471.", "who repairs the winch?", "Ünïcode, 日本語 and a tick ✓", "a\n\n  b\tc  ", "UPPER lower 12345 !@#$%"]
docs = [open(f, encoding="utf-8").read() for f in sorted(glob.glob(ROOT + "/specs/*.md") + glob.glob(ROOT + "/docs/*.md") + glob.glob(ROOT + "/deploy/*/README.md"))]
texts = base + [p + t for p in ("search_query: ", "search_document: ") for t in base] + [d[i:i + n] for d in docs for i, n in ((0, 300), (800, 1500), (1000, 4000)) if len(d) > i]

problems, low, norms, ms = [], [], [], {"old": [], "new": []}
def pair(name, x, y):
    low.append((cos(x, y), name)); norms.extend([norm(x), norm(y)])
    if len(x) != a.dim or len(y) != a.dim: problems.append("%s: %d and %d dimensions, want %d" % (name, len(x), len(y), a.dim))
try:
    for i, t in enumerate(texts):
        v = {}
        for side in ("old", "new"):
            start = time.time(); v[side] = embed(side, t); ms[side].append((time.time() - start) * 1000)
        pair("text %d (%d characters)" % (i, len(t)), v["old"], v["new"])
    # as the OpenAI client library asks for them: several texts in one call, base64 numbers, "dimensions" set
    for i, (x, y) in enumerate(zip(embed("old", texts[:8]), embed("new", texts[:8]))): pair("batch item %d" % i, x, y)
    pair("base64", embed("old", texts[1], encoding_format="base64"), embed("new", texts[1], encoding_format="base64"))
    pair("dimensions set", embed("old", texts[1], dimensions=a.dim), embed("new", texts[1], dimensions=a.dim))
    control = [cos(embed(s, texts[2]), embed(s, "search_query: " + texts[2])) for s in ("old", "new")]
except (urllib.error.URLError, OSError, KeyError) as e:
    print("cannot compare: %s %s" % (e, getattr(e, "read", lambda: b"")()[:300])); sys.exit(2)

low.sort()
print("texts compared: %d, lowest cosine similarity %.7f (%s), median %.7f" % (len(low), low[0][0], low[0][1], low[len(low) // 2][0]))
print("vector length: %.6f to %.6f (want 1)" % (min(norms), max(norms)))
print("control, same text with and without a task prefix: %.4f old, %.4f new (must be clearly below %.4f)" % (*control, a.min))
print("median time: old %.0f ms, new %.0f ms" % tuple(sorted(ms[s])[len(ms[s]) // 2] for s in ("old", "new")))
if low[0][0] < a.min: problems.append("%d texts are below %.4f" % (sum(c < a.min for c, _ in low), a.min))
if min(norms) < 0.999 or max(norms) > 1.001: problems.append("vectors are not normalised")
if max(control) > a.min: problems.append("the control does not differ, so this test cannot see a prefix mismatch")

# Longer than the model's 2048 tokens: Ollama cuts the text, llama.cpp refuses it unless the caller cuts it first.
long = "\n".join(docs)
for n in (8000, 16000):
    try: x = embed("old", long[:n])
    except urllib.error.HTTPError as e: print("%d characters: old server refuses (HTTP %d)" % (n, e.code)); continue
    try: print("%d characters: both answer, cosine similarity %.7f" % (n, cos(x, embed("new", long[:n]))))
    except urllib.error.HTTPError as e: print("%d characters: old server answers, new server refuses (HTTP %d: %s)" % (n, e.code, e.read()[:140].decode(errors="replace"))); problems.append("the new server refuses a text of %d characters that the old one accepts" % n)
for p in problems: print("PROBLEM:", p)
print("RESULT:", "different" if problems else "same vectors"); sys.exit(1 if problems else 0)
