"""Swarm scheduler (spec 13): Haiku plans and judges, local qwen does bounded steps, scripts own routing, caps and verification.
Usage: swarm.py <task.yaml> [--dry-run] [--run-id ID]   |   swarm.py --preflight
Exit codes: 0 ok / skipped / dry-run, 1 failed, 2 usage or refused, 3 capped."""
import concurrent.futures as cf, fcntl, json, os, re, shutil, sys, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib, route, verifiers, workers

MAX_PLAN_STEPS = 12
CHAT_PARALLEL = 2
STEP_PARALLEL = 4  # default steps in flight per run: the two local slots plus two Haiku overflow slots
CTX_CHARS = 40000  # about 10K tokens of context per step, under the 16K budget


class Capped(Exception):
    pass


class Failed(Exception):
    pass


def envint(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def paused():
    return os.path.exists(os.path.join(os.environ.get("HERMES_HOME", "/opt/data"), "ESTOP"))


def prompt_text(name, **kw):
    """Fill {{name}} placeholders in one pass, so a value that itself contains a placeholder is not filled again."""
    t = open(os.path.join(HERE, "prompts", name + ".v1.txt")).read()
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(kw[m.group(1)]) if m.group(1) in kw else m.group(0), t)


def refuse(msg):
    print("refused: " + msg, file=sys.stderr)
    sys.exit(2)


def check_repo(task):
    repo = task.get("repo", "")
    allowed = [r.strip() for r in os.environ.get("SWARM_ALLOWED_REPOS", "").split(",") if r.strip()]
    if repo and repo not in allowed:
        refuse("repo %r is not in SWARM_ALLOWED_REPOS (unset means none)" % repo)


def fetch_items(task):
    """Inputs for the plan. Only source type github_changes (public repo, unauthenticated, through the egress proxy)."""
    src = task.get("source") or {}
    if not src:
        return []
    if src.get("type") != "github_changes":
        raise Failed("unknown source type")
    api = os.environ.get("SWARM_GITHUB_API", "https://api.github.com")
    repo = task["repo"]

    def get(path):
        req = urllib.request.Request(api + path, headers={"Accept": "application/vnd.github+json", "User-Agent": "dsm-shai-swarm"})
        return json.load(urllib.request.urlopen(req, timeout=30))
    try:
        commits = get("/repos/%s/commits?per_page=%d" % (repo, int(src.get("commits", 5))))
        items, seen = [], set()
        for c in commits:
            for f in get("/repos/%s/commits/%s" % (repo, c["sha"])).get("files", []):
                if f["filename"] in seen or len(items) >= int(src.get("max_items", 6)):
                    continue
                seen.add(f["filename"])
                items.append({"id": f["filename"], "text": (f.get("patch") or "(no textual patch)")[:3000]})
    except (OSError, ValueError, KeyError) as e:
        raise Failed("source fetch failed: %s" % type(e).__name__)
    return items


def validate_plan(plan, items, max_steps):
    """Return a list of problems (empty means valid). Capped is raised by the caller for a plan over max_steps."""
    bad = []
    steps = plan.get("steps") if isinstance(plan, dict) else None
    if not isinstance(steps, list) or not steps:
        return ["steps missing"]
    if len(steps) > MAX_PLAN_STEPS:
        return ["more than %d steps" % MAX_PLAN_STEPS]
    if not all(isinstance(s, dict) for s in steps):
        return ["step is not an object"]
    ids = [s.get("id") for s in steps]
    if len(set(ids)) != len(steps) or not all(isinstance(i, str) and i for i in ids):
        return ["step ids missing or duplicated"]
    known = {i["id"] for i in items}
    for s in steps:
        if s.get("tag") not in route.TAGS:
            bad.append("%s: tag must be normal or hard" % s["id"])
        if not isinstance(s.get("instruction"), str) or not s["instruction"].strip():
            bad.append("%s: instruction missing" % s["id"])
        deps, inputs = s.get("deps", []), s.get("inputs", [])
        if not isinstance(deps, list) or any(d not in ids or d == s["id"] for d in deps):
            bad.append("%s: bad deps" % s["id"])
        if not isinstance(inputs, list) or any(i not in known for i in inputs):
            bad.append("%s: unknown input" % s["id"])
    if not bad:  # acyclic: peel steps whose deps are all peeled
        left = {s["id"]: set(s.get("deps") or []) for s in steps}
        while left:
            ready = [k for k, d in left.items() if not d]
            if not ready:
                return ["dependency cycle"]
            for k in ready:
                del left[k]
            for d in left.values():
                d.difference_update(ready)
    return bad


def static_plan(task, items):
    """The dry-run plan: built by script, no model call, so a dry run makes no worker call and spends nothing.
    One normal step per input and one hard step that merges them; the live plan comes from the orchestrator."""
    steps = [{"id": "s%d" % n, "title": "summarise " + i["id"], "tag": "normal", "deps": [], "inputs": [i["id"]],
              "instruction": "Summarise what changed in this input in 2 to 3 sentences."} for n, i in enumerate(items[:MAX_PLAN_STEPS - 1], 1)]
    steps.append({"id": "merge", "title": "merge", "tag": "hard", "deps": [s["id"] for s in steps], "inputs": [],
                  "instruction": "Merge the summaries into one short report: " + task["goal"]})
    return {"steps": steps}


def json_in(text):
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return None

OV_RECALL_CHARS = 1500  # most memory text a recall adds to a planner prompt
RECALL_BOILERPLATE = (".abstract.md", ".overview.md")  # OpenViking's scope descriptions, never an outcome

def ov_url():
    return os.environ.get("SWARM_OPENVIKING_MCP", "http://openviking.openviking.svc:1933/mcp")

def _rpc_reply(body, rid):
    """The JSON-RPC reply with id `rid`, from a body that is server-sent events or plain JSON."""
    for line in body.splitlines():
        if line.strip().startswith("data:"):
            try:
                msg = json.loads(line.strip()[5:])
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("id") == rid:
                return msg
    return json.loads(body)

def openviking_call(name, arguments, timeout=30):
    """One tool call on OpenViking's MCP endpoint (initialize, initialized, tools/call). Returns the call's result object.
    Raises OSError or ValueError on any transport or protocol failure."""
    url, key = ov_url(), os.environ.get("OPENVIKING_KEY", "")

    def rpc(method, params, sid=None, rid=None):
        h = {"X-API-Key": key, "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if sid:
            h["Mcp-Session-Id"] = sid
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if rid is not None:
            msg["id"] = rid
        with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(msg).encode(), headers=h), timeout=timeout) as r:
            return r.headers.get("Mcp-Session-Id"), r.read().decode()
    sid, _ = rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "swarm", "version": "1"}}, rid=1)
    rpc("notifications/initialized", {}, sid)
    _, body = rpc("tools/call", {"name": name, "arguments": arguments}, sid, rid=2)
    msg = _rpc_reply(body, 2)
    if "error" in msg:
        raise ValueError("openviking %s: JSON-RPC error" % name)
    return msg.get("result") or {}

def _text_of(result):
    if not isinstance(result, dict) or result.get("isError"):
        return ""
    return "\n".join(c["text"] for c in result.get("content", []) if isinstance(c, dict) and isinstance(c.get("text"), str))

def remember_exchange(user, assistant):
    """Store one two-message exchange in OpenViking (MCP `remember`; a one-line remember extracts nothing). Returns True only when
    the server reports no error. Never raises: OpenViking being down must not fail a run. Text is redacted and bounded first."""
    if not os.environ.get("OPENVIKING_KEY"):
        return False
    msgs = [{"role": "user", "content": lib.redact(user)[:1500]}, {"role": "assistant", "content": lib.redact(assistant)[:1500]}]
    try:
        return openviking_call("remember", {"messages": msgs}).get("isError") is False
    except Exception:  # best effort by design: any failure is recorded as not remembered
        return False

def _find_items(text):
    """(uri, snippet) for each hit in a `find` reply. A hit is a line `- [kind pct] viking://...` with its snippet indented below."""
    items, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^- \[[^\]]*\] (viking://\S+)\s*$", line)
        if m:
            cur = (m.group(1), [])
            items.append(cur)
        elif cur is not None and line.startswith("    "):
            cur[1].append(line.strip())
        elif line.strip():
            cur = None
    return [(u, "\n".join(snip).strip()) for u, snip in items]

def recall(query):
    """Earlier outcomes about `query`. `find` is scoped to the memories directory (an unscoped find returns scope boilerplate).
    Hits that are boilerplate (.abstract.md, .overview.md) or have no snippet are dropped; up to two remaining items are read.
    Returns text of at most OV_RECALL_CHARS, or "" when there is no key, nothing matched, or OpenViking failed.
    The text is untrusted: callers wrap it."""
    if not os.environ.get("OPENVIKING_KEY"):
        return ""
    scope = os.environ.get("SWARM_OPENVIKING_SCOPE", "viking://user/hermes/memories/")
    try:
        hits = _find_items(_text_of(openviking_call("find", {"query": query[:200], "target_uri": scope, "limit": 5})))
    except Exception:
        return ""
    keep = [(u, snip) for u, snip in hits if not u.endswith(RECALL_BOILERPLATE) and snip][:2]
    parts = []
    for uri, snip in keep:
        try:
            content = _text_of(openviking_call("read", {"uri": uri})).strip()
        except Exception:
            content = ""
        parts.append(content or snip)
    return "\n\n".join(p for p in parts if p)[:OV_RECALL_CHARS]


class Run:
    def __init__(self, task, args):
        self.task, self.dry = task, "--dry-run" in args
        self.id = args[args.index("--run-id") + 1] if "--run-id" in args else time.strftime("%Y%m%dT%H%M%S")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", self.id) or ".." in self.id:
            refuse("bad run id")
        self.orch = os.environ.get("SWARM_ORCHESTRATOR") or "haiku"  # empty (an unset make variable) means the default
        if self.orch not in ("haiku", "chat"):
            refuse("SWARM_ORCHESTRATOR must be haiku or chat")
        self.haiku_par = envint("SWARM_HAIKU_PARALLEL", 2)
        self.max_steps = int(task.get("max_steps", 12))
        # Steps in flight at once (spec 13 amendment 2026-12-10, second). Task key max_parallel_steps, else SWARM_STEP_PARALLEL, else 4.
        # Bounded by what can run: the local slots plus the Haiku slots (only the local slots under SWARM_ORCHESTRATOR=chat, which never
        # overflows), so the extra steps always have somewhere to go and the daily and per-run Haiku caps still apply per call.
        try:
            want = int(task.get("max_parallel_steps") or envint("SWARM_STEP_PARALLEL", STEP_PARALLEL))
        except (TypeError, ValueError):
            want = STEP_PARALLEL
        want = want if want >= 1 else STEP_PARALLEL
        room = CHAT_PARALLEL + (self.haiku_par if self.orch != "chat" else 0)
        self.step_par = max(1, min(want, room, MAX_PLAN_STEPS))
        self.max_haiku = int(task.get("max_haiku_calls", 10))
        self.deadline = time.time() + float(task.get("timeout_minutes", 30)) * 60
        self.dir = os.path.join(lib.STATE, "runs", self.id)
        self.sem = {"chat": threading.BoundedSemaphore(CHAT_PARALLEL), "haiku": threading.BoundedSemaphore(self.haiku_par)}
        self.lock = threading.Lock()
        self.calls = {"chat": 0, "haiku": 0, "overflow": 0}
        self.bytes = {"in": 0, "out": 0}
        self.chat_tokens = 0
        self.steps, self.outputs, self.stop = [], {}, False

    # ---- one worker call, under the caps ----------------------------------------------------------------------------
    def call(self, tier, prompt, json_mode=False):
        with self.lock:
            if time.time() > self.deadline:
                raise Capped("timeout")
            if tier == "haiku":
                if self.calls["haiku"] >= self.max_haiku:
                    raise Capped("max_haiku_calls")
                self.calls["haiku"] += 1
            else:
                self.calls["chat"] += 1
            self.bytes["in"] += len(prompt)
        if tier == "chat" and self.orch != "chat":  # spec 13 amendment 2026-12-10: overflow only when the owner did not choose local-only
            text = self.chat_or_overflow(prompt, json_mode)
        else:
            text = self.call_tier(tier, prompt, json_mode)
        with self.lock:
            self.bytes["out"] += len(text)
        return text

    def call_tier(self, tier, prompt, json_mode=False, busy_raises=False):
        with self.sem[tier]:  # the scheduler is the only flow control; 429s are never used for it
            try:
                text, usage = workers.call_haiku(prompt) if tier == "haiku" else workers.call_chat(prompt, json_mode=json_mode, busy_raises=busy_raises)
            except workers.HaikuUnavailable as e:
                if tier == "haiku":
                    with self.lock:
                        self.calls["haiku"] -= 1  # a refused call did not reach Anthropic
                raise Capped(str(e))
        with self.lock:
            self.chat_tokens += int(usage.get("total_tokens", 0) or 0)
        return text

    def overflow(self, prompt, json_mode):
        """Send a chat-tier call to Haiku at once because the local slots are full. Returns the text, or None when Haiku may not or
        cannot take it (max_haiku_calls, daily cap, disabled, no free Haiku slot, a failed call, an unparseable JSON reply); the caller
        then takes the local path. The call counts as a Haiku call and not as a chat call."""
        if not self.sem["haiku"].acquire(blocking=False):
            return None
        counted = False
        try:
            with self.lock:
                if self.calls["haiku"] >= self.max_haiku:
                    return None
                self.calls["haiku"] += 1
                self.calls["chat"] -= 1  # counted as a chat call by call(); it is a Haiku call now
                counted = True
            try:
                text, _ = workers.call_haiku(prompt)
            except workers.HaikuUnavailable:
                with self.lock:  # a refused call did not reach Anthropic
                    self.calls["haiku"] -= 1
                    self.calls["chat"] += 1
                return None
            except workers.WorkerError:
                with self.lock:  # the wrapper ran, so the Haiku call stays counted; the local path is a new chat call
                    self.calls["chat"] += 1
                return None
            if json_mode and json_in(text) is None:  # Haiku has no json_mode: the prompt asks for JSON, so check it parses
                with self.lock:
                    self.calls["chat"] += 1
                return None
            with self.lock:
                self.calls["overflow"] += 1
            return text
        finally:
            self.sem["haiku"].release()

    def chat_or_overflow(self, prompt, json_mode):
        if not self.sem["chat"].acquire(blocking=False):  # the swarm's own two slots are taken
            text = self.overflow(prompt, json_mode)
            if text is not None:
                return text
            self.sem["chat"].acquire()
        try:
            try:
                text, usage = workers.call_chat(prompt, json_mode=json_mode, busy_raises=True)
            except workers.ChatBusy:  # LiteLLM's slots are taken (extraction, another swarm)
                text = None
        finally:
            self.sem["chat"].release()
        if text is None:
            text = self.overflow(prompt, json_mode)
            if text is not None:
                return text
            return self.call_tier("chat", prompt, json_mode)  # old path: wait for the semaphore, retry the 429s
        with self.lock:
            self.chat_tokens += int(usage.get("total_tokens", 0) or 0)
        return text

    def build_plan(self, items):
        listing = workers.untrusted("input names", "\n".join("- %s (%d chars)" % (i["id"], len(i["text"])) for i in items) or "(no inputs)")
        tier = "chat" if self.orch == "chat" else "haiku"
        problems = []
        for attempt in (1, 2):
            p = prompt_text("plan", goal=self.task["goal"], items=listing, max_steps=min(self.max_steps, MAX_PLAN_STEPS),
                            history="(no memory is used for this job)",
                            problems=("Your previous plan was invalid: " + "; ".join(problems)) if problems else "")
            plan = json_in(self.call(tier, p, json_mode=True))
            problems = ["the reply was not a single JSON object; reply with only the JSON object and no other text"] if plan is None else validate_plan(plan, items, self.max_steps)
            if not problems:
                if len(plan["steps"]) > self.max_steps:
                    raise Capped("max_steps")
                return plan
        raise Failed("invalid plan: " + "; ".join(problems)[:200])

    # ---- one step: the retry ladder is same tier once, next tier once, then fail --------------------------------------
    def step_prompt(self, step, items):
        by_id = {i["id"]: i for i in items}
        parts = [prompt_text("worker", title=step.get("title", step["id"]), instruction=step["instruction"])]
        for i in (step.get("inputs") or []):
            parts.append(workers.untrusted("input " + i, by_id[i]["text"]))
        for d in (step.get("deps") or []):
            parts.append(workers.untrusted("result of step " + d, self.outputs[d][:12000]))
        return "\n\n".join(parts)[:CTX_CHARS]

    def run_step(self, step, items):
        stat = {"id": step["id"], "tag": step["tag"], "attempts": 0, "tiers": [], "verifier": "", "fails": [], "ok": False}
        local_failures, prev = 0, None
        names = list(self.task.get("verifiers") or [])
        # cites_inputs suits a summary, which must name what it summarises. A file-writing step (file_block) returns the whole new file,
        # which need not mention its own path, and the check failed it for that (3 repo-work runs).
        if step.get("inputs") and "file_block" not in names:
            names.append("cites_inputs")
        ctx = {"input_ids": (step.get("inputs") or []), "min_chars": self.task.get("min_chars", 40),
               "allowed_paths": self.task.get("allowed_paths", []), "max_chars": self.task.get("max_chars", 8000),
               "orig_len": step.get("orig_len"), "orig_text": step.get("orig_text"), "allow_heading_change": step.get("allow_heading_change"), "min_keep_pct": step.get("min_keep_pct", 70)}
        prompt = self.step_prompt(step, items)
        for attempt in (1, 2, 3):
            tier = route.route(step["tag"], local_failures, self.orch)
            if attempt == 3 and tier == prev:
                break  # no higher tier left
            prev = tier
            stat["attempts"] += 1
            stat["tiers"].append(tier)
            if self.stop:
                raise Failed("stopped")
            try:
                text = self.call(tier, prompt)
            except workers.WorkerError as e:
                stat["verifier"] = str(e)[:80]
                stat["fails"].append(stat["verifier"])
                if tier == "chat":
                    local_failures += 1
                continue
            ok, why = verifiers.run(names, text, ctx)
            stat["verifier"] = why or "ok"
            if not ok:
                stat["fails"].append(why[:80])  # the reason only, never the model's text
            if ok:
                os.makedirs(os.path.join(self.dir, "steps"), exist_ok=True)
                tmp = os.path.join(self.dir, "steps", step["id"] + ".out.tmp")
                open(tmp, "w").write(text)
                os.replace(tmp, os.path.join(self.dir, "steps", step["id"] + ".out"))  # only a verified result is kept
                self.outputs[step["id"]] = text
                stat["ok"] = True
                with self.lock:
                    self.steps.append(stat)
                return
            if tier == "chat":
                local_failures += 1
        with self.lock:
            self.steps.append(stat)
        # the last reason (never the model's text) goes in the message: the digest said only "failed its verifier" for 26 repo-work runs
        raise Failed("step %s failed its verifier: %s" % (step["id"], (stat["fails"][-1] if stat["fails"] else "no reason recorded")[:120]))

    def execute(self, plan, items):
        pending = {s["id"]: s for s in plan["steps"]}
        running, done = {}, set()
        with cf.ThreadPoolExecutor(max_workers=self.step_par) as ex:
            err = None
            while (pending or running) and err is None:
                if paused() or lib.disabled_reason(self.orch != "chat"):
                    err = Capped("kill switch")
                    break
                for sid in [k for k, s in pending.items() if all(d in done for d in (s.get("deps") or []))]:
                    running[ex.submit(self.run_step, pending.pop(sid), items)] = sid
                finished, _ = cf.wait(running, timeout=1, return_when=cf.FIRST_COMPLETED)
                for f in finished:
                    sid = running.pop(f)
                    try:
                        f.result()
                        done.add(sid)
                    except (Capped, Failed) as e:
                        err = err or e
            self.stop = True
            for f in running:
                f.cancel()
        if err:
            raise err
        sinks = [s["id"] for s in plan["steps"] if not any(s["id"] in (t.get("deps") or []) for t in plan["steps"])]
        return "\n\n".join(self.outputs[i] for i in sinks)

    def remember(self, task_name, report):
        """The swarm's record of a finished run, stored through remember_exchange. Returns True when OpenViking stored it."""
        return remember_exchange("Swarm task %s run %s (%s): %s" % (task_name, self.id, lib.today(), self.task["goal"]), report)

def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 2
    task_path = argv[0]
    try:
        task = lib.load_task(task_path)
        for k in ("name", "goal"):
            assert task.get(k), k
    except (OSError, ValueError, AssertionError) as e:
        print("bad task file: %s" % e, file=sys.stderr); return 2
    if not task.get("repo"):
        refuse("task has no repo; every task names its target repo")
    check_repo(task)
    name = str(task["name"])
    run = Run(task, argv[1:])
    if run.haiku_par < 1:
        refuse("SWARM_HAIKU_PARALLEL must be at least 1")
    if run.orch == "haiku" and run.haiku_par > envint("CLAUDE_HAIKU_PARALLEL", 2):
        refuse("SWARM_HAIKU_PARALLEL=%d exceeds CLAUDE_HAIKU_PARALLEL; raise the wrapper variable first" % run.haiku_par)
    os.makedirs(os.path.join(lib.STATE, "locks"), exist_ok=True)
    lockf = open(os.path.join(lib.STATE, "locks", name + ".lock"), "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("skipped: locked"); lib.audit({"task": name, "status": "skipped", "reason": "locked"}); return 0
    why = "hermes paused" if paused() else lib.disabled_reason(run.orch != "chat")
    if why:
        print("skipped: " + why); lib.audit({"task": name, "status": "skipped", "reason": why}); lib.write_metrics(); return 0

    if task.get("kind") == "repo_work":  # spec 14: same caps, routing and kill switches, different flow
        import repo_work
        return repo_work.main(task, run, sys.modules[__name__], lockf, name)
    status, reason, report, t0 = "ok", "", "", time.time()
    plan = {"steps": []}
    try:
        items = fetch_items(task)
        plan = static_plan(task, items) if run.dry else run.build_plan(items)
        if run.dry:
            bad = validate_plan(plan, items, run.max_steps)
            if bad:
                raise Failed("invalid plan: " + "; ".join(bad))
            if len(plan["steps"]) > run.max_steps:  # a dry run applies the same cap a real run would
                raise Capped("max_steps")
        os.makedirs(run.dir, exist_ok=True)
        json.dump(plan, open(os.path.join(run.dir, "plan.json"), "w"), indent=1)
        if run.dry:
            print(json.dumps({"task": name, "orchestrator": run.orch, "plan": plan}, indent=1))
        else:
            report = run.execute(plan, items)
            open(os.path.join(run.dir, "report.md"), "w").write(report)
    except Capped as e:
        status, reason = "capped", str(e)
    except (Failed, workers.WorkerError) as e:
        status, reason = "failed", str(e)
    except Exception as e:  # never exit without an audit entry and a digest line
        status, reason = "failed", "internal error: %s" % type(e).__name__
    if status == "failed":  # discard uncommitted work: nothing outside the run dir is ever written, so the work dir goes
        shutil.rmtree(os.path.join(run.dir, "work"), ignore_errors=True)
        for f in os.listdir(os.path.join(run.dir, "steps")) if os.path.isdir(os.path.join(run.dir, "steps")) else []:
            if f.endswith(".tmp"):
                os.remove(os.path.join(run.dir, "steps", f))
    remembered = run.remember(name, report) if (status == "ok" and not run.dry and report) else False
    entry = lib.audit({"task": name, "run_id": run.id, "status": status, "reason": reason, "dry_run": run.dry,
                       "orchestrator": run.orch, "plan_steps": len(plan["steps"]), "steps": run.steps,
                       "chat_calls": run.calls["chat"], "haiku_calls": run.calls["haiku"], "overflow_calls": run.calls["overflow"], "bytes_in": run.bytes["in"],
                       "bytes_out": run.bytes["out"], "chat_tokens": run.chat_tokens, "remembered": remembered,
                       "seconds": int(time.time() - t0)})
    lib.digest("%s %s%s%s (chat %d, haiku %d)" % (name, status, " dry-run" if run.dry else "", ": " + reason if reason else "",
                                                  run.calls["chat"], run.calls["haiku"]))
    lib.write_metrics()
    print(lib.redact("%s: %s %s" % (name, status, reason)))
    return {"ok": 0, "capped": 3}.get(status, 1)


def preflight():
    import subprocess
    rc = 0
    for t in ("git", "curl", "flock", "timeout"):
        found = shutil.which(t)
        print("%-8s %s" % ("ok" if found else "MISSING", t)); rc |= 0 if found else 1
    os.makedirs(lib.STATE, exist_ok=True)
    try:
        open(os.path.join(lib.STATE, ".w"), "w").close(); os.remove(os.path.join(lib.STATE, ".w")); print("ok       state dir writable (%s)" % lib.STATE)
    except OSError:
        print("MISSING  writable %s" % lib.STATE); rc = 1
    p = subprocess.run(["bash", workers.HAIKU_BIN, "--preflight"], capture_output=True, text=True)
    print(p.stdout.strip() + ("" if p.returncode == 0 else "\nnote     haiku preflight failed (SWARM_ORCHESTRATOR=chat still works)"))
    used, cap = lib.haiku_calls_today(), envint("CLAUDE_HAIKU_DAILY_CALLS", 200)
    print(("ok       haiku calls today %d of %d" if used < cap else "FAIL     haiku daily cap spent %d of %d") % (used, cap))
    try:
        workers.call_chat("Reply with the single word OK.", timeout=60); print("ok       chat reachable through LiteLLM")
    except workers.WorkerError as e:
        print("MISSING  chat: %s" % e); rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(preflight() if "--preflight" in sys.argv[1:] else main(sys.argv[1:]))
