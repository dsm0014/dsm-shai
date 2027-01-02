# deploy/hermes

The live Hermes Agent 0.23.1 (spec 04), namespace `hermes`. It shares its memory with Claude Code (spec 24), runs the repo maintainer (spec 16), and holds the Haiku wrapper (spec 12). The private chat and the instance for delegated tasks are newer and separate: `deploy/hermes-next/`.

| Container | What it does |
|---|---|
| `hermes` | the agent and its gateway |
| `metrics` | serves the numbers of the nightly job and the maintainer to Prometheus (port 9101) |
| `realm-exec` | carries out the commands of the realm page (`realm-exec.patch.md`) |

The repo maintainer runs in its own pod, from a CronJob.

## Image

`dsm-shai/hermes:v0.23.1-3`: the upstream image, pinned by digest in `image/Dockerfile`, plus the Claude Code CLI (spec 12), the OpenViking plugin (spec 24) and one patch. `scripts/build-hermes-image.sh` builds it and loads it into k3s. There is no registry, so load a new tag **before** merging it. The maintainer and the LiteLLM key job still use `-2`, and the `metrics` container uses the upstream image.

## Pod

- Runs as `hermes` (UID 10000) with `runAsNonRoot`, `RuntimeDefault` seccomp, no privilege escalation, all capabilities dropped. The upstream s6 init (root PID 1) is bypassed: the command is `/opt/hermes/docker/main-wrapper.sh gateway run`. An init container has already set ownership and seeded config.
- Headless: the long-lived foreground gateway. `hermes -z "..."` (one-shot) and `hermes chat` both use it.
- `/opt/data` (`HERMES_HOME`) is PVC `hermes-home` (10Gi, `local-path`, WSL ext4). Persistence verified across a pod replacement. The image uses `/opt/data`, not `~/.hermes`.
- `/workspace` is an `emptyDir` with `sizeLimit: 10Gi`.
- ServiceAccount `hermes`, `automountServiceAccountToken: false`. No token directory in the pod. No RBAC.
- No `hostPath`, no Docker or containerd socket. Requests 500m/2Gi, limits 2/4Gi.

## Config (`config.yaml`, ConfigMap `hermes-config`)

Copied to `/opt/data/config.yaml` by the init container on every start. The ConfigMap is the source of truth.

- `model`: `provider: custom`, `base_url: http://chat.llamacpp.svc:8080/v1`, `default: chat`, `context_length: 98304` (must equal `-c` in `deploy/llamacpp/model.args`; Hermes's floor is 64K), `key_env: LITELLM_HERMES_KEY`.
- `agent.reasoning_effort: medium`: Qwen 3.8 picks tools with thinking on. `ministral-3:14b` has no thinking mode, so a rollback to it needs `none`. Why the other settings are what they are: [`docs/history/hermes-tool-use.md`](../../docs/history/hermes-tool-use.md).
- `agent.disabled_toolsets: [memory, web, browser]`: OpenViking is the only memory backend (it is called over MCP, and by the plugin below); `browser` is off because no browser backend is deployed. `terminal.cwd: /workspace` because the image cwd `/opt/hermes` is read-only. `web` is off because its search and scrape backends are cloud APIs (Parallel, Firecrawl) that need API keys and are refused by the egress proxy; Hermes reads GitHub with `terminal` (`curl`, `git`) through the proxy instead.
- `mcp_servers.openviking`: `http://openviking.openviking.svc:1933/mcp`, header `X-API-Key: ${OPENVIKING_KEY}` (tenant key for account `hermes`).

Secrets (SOPS, `deploy/secrets/hermes.sops.yaml`): `litellm-key` (the old LiteLLM key; llama.cpp ignores it) and `openviking-key` (tenant user key). Both enter the pod as env vars.

### After a restart

If Hermes replies with nothing or "waiting for the provider to recover", check mesh enrolment first (`deploy/istio/README.md`, "Restart recovery"). To restart it: `kubectl -n hermes rollout restart deploy/hermes --field-manager=flux-client-side-apply`. Without that option Flux undoes the restart, which restarts the pod a second time.

## Nightly specter job (spec 11)

A nightly job that evaluates the owner's `claude-specter` repository against open-source equivalents on GitHub, then either writes improvement specs (Mode A) or implements one (Mode B), opens a pull request and merges it when the guardrails pass. **It is built but not scheduled.** The token is in place and `NIGHTLY_REPO` points at a private rehearsal copy. Hermes cron cannot carry the token, so the job has to move to a Kubernetes CronJob like the maintainer before it can run at night (`.specter/tasklist.md`, section 0).

| Part | Where |
|---|---|
| Scripts and prompts (source) | `deploy/hermes/jobs/nightly-specter/` |
| In the pod (read-only ConfigMap `hermes-nightly-specter`) | `/opt/jobs/nightly-specter/` |
| State: lock, `runs/<date>.json`, `audit.jsonl`, `digest.log`, `metrics.prom` | `/opt/data/nightly-specter/` (PVC) |
| Clone and scratch | `/workspace/claude-specter`, `/tmp` (lost on restart; an interrupted run is abandoned) |
| Settings (ConfigMap `nightly-specter-env`) | `NIGHTLY_ALLOWED_REPOS` (isolation guard: the job refuses any `NIGHTLY_REPO` not listed, in `run.sh` and `gh_api.repo()`; add the real repo here at go-live), `NIGHTLY_REPO` (owner/name; `dsm0014/claude-specter-auto`, the private rehearsal copy, until the real repo is switched in), `IMPL_PROBATION_NIGHTS=1`, caps 400 lines / 12 files, 5 repos, 3 specs, 90 min wall clock |
| Token | Secret `hermes-github`, key `token`, env `GITHUB_TOKEN` (optional) |
| Egress | `deploy/istio/egress/` (Squid: restricted listener `:3128` for GitHub, Anthropic and Discord; research listener `:3129`, Haiku only) |
| Metrics and alerts | sidecar on 9101, `deploy/monitoring/extras/nightly-alerts.yaml` |

**How a run works.** `run.sh` takes a `flock`, checks the configuration and the kill switches, then `orchestrate.py` clones the repo and `select_mode.py` picks the mode (the model never does). Every model call is one `hermes -z` with a versioned prompt and is followed by a script verifier; a step gets two attempts. `guard.py` checks the diff (paths, size, secrets, spec structure) before anything is pushed. The model's own claim of success is not used.

**Tests (offline, no cluster, no network, no model):** `sh deploy/hermes/jobs/nightly-specter/tests/run_tests.sh` runs 36 tests with a stub GitHub API, a stub `hermes` and fixture repos.

### Going live (the owner's steps)

1. Create a fine-grained token (or a GitHub App installation token) for all repositories: Contents read/write, Pull requests read/write, Metadata read. No Administration, no Workflows. The current token expires 2027-02-14. Because the token reaches every repository, the isolation guard (`NIGHTLY_ALLOWED_REPOS` for the nightly job, `MAINT_ALLOWED_REPOS` and `SWARM_ALLOWED_REPOS` for the maintainer) is what limits where the jobs may write.
2. Encrypt it. Write a `Secret` named `hermes-github` in namespace `hermes` with `stringData.token`, then `sops --encrypt --filename-override deploy/secrets/hermes-github.sops.yaml <file> > deploy/secrets/hermes-github.sops.yaml`, delete the plaintext file, add the new file to `deploy/secrets/kustomization.yaml`, run `bash scripts/check-sops.sh`, commit. Never commit the plaintext.
3. Set `NIGHTLY_REPO=owner/name` in `deploy/hermes/kustomization.yaml` (`nightly-specter-env`). Point it at a **throwaway fork** first.
4. After the merge reconciles, restart Hermes (see "After a restart") and check the pod is Ready.
5. Verify in the pod: `kubectl -n hermes exec "$(scripts/hermes-pod.sh)" -c hermes -- bash /opt/jobs/nightly-specter/run.sh --preflight` (checks python3, git, flock, curl, timeout, hermes and the state directory; installs nothing). On 2026-11-16 the image had git, curl, flock, timeout and Python 3.14, and no `gh` or `jq` (the job uses the REST API).
6. Verify the proxy (see `deploy/istio/egress/README.md`, "Verify before use"), then run `bash /opt/jobs/nightly-specter/run.sh --dry-run` and read `audit.jsonl`.
7. Rehearse on the fork: a dry run, a Mode A run (up to 3 specs), then a Mode B run, the forced-failure case, `hermes pause`, and the one-PR-per-night case.
8. **Does not work as written** (Hermes cron removes `GITHUB_TOKEN`; use a CronJob instead). The original step: register the cron entry **paused**: `sh /opt/jobs/nightly-specter/register-cron.sh` prints the `hermes cron create` command (`--script ... --no-agent --paused`). Check that `--script` accepts a path outside `HERMES_HOME`; if not, copy `run.sh` into the directory Hermes expects. Resume with `hermes cron resume <id>` only after the rehearsal. Point `NIGHTLY_REPO` at the real repository last.

### Human override

Merges are **unattended**: no one reads a diff before it reaches `main` of the target repository. Spec-only pull requests merge from night 1; implementation pull requests merge only after `IMPL_PROBATION_NIGHTS` clean nights in a row (default **1**, the owner's choice so that work keeps progressing if a PR is not reviewed within a day; `0` merges from the first night). In practice the first real Mode A run is the clean night, so later implementation PRs merge on their own. After a failed run or a revert the count is 0 again: the next implementation PR stays open for review and the following night reports `HOLD` until it is merged or closed. The owner can stop or undo it at any point:

- **Stop now:** `hermes pause` (halts cron dispatch and new gateway turns; `hermes resume` lifts it), or `touch /opt/data/nightly-specter/disabled` in the pod, or commit a `.nightly-disabled` file to the target repo's default branch.
- **Force review:** turn on required reviews in branch protection on the target repo; the merge call then fails and the PR stays open (the next night reports HOLD).
- **Revert a merge:** `git revert -m 1 <merge-sha>` on the target repo, then `python3 /opt/jobs/nightly-specter/lib.py record-revert "<reason>"` in the pod so the clean-night count resets.
- **Revoke access:** delete the token in GitHub. The job then fails closed, writes `FAILED` to `digest.log` and the alerts fire.
- **Rotate:** create the new token, edit the SOPS file, commit, let Flux reconcile, restart Hermes, run `--dry-run`, then revoke the old token.

### Alerts

`digest.log` (one line per run) is the primary signal; the metrics (`nightly_specter_last_success_timestamp`, `nightly_specter_last_run_status`, `nightly_specter_consecutive_failures`) feed Prometheus rules `NightlySpecterStale`, `NightlySpecterLastRunFailed` and `NightlySpecterRepeatedFailures`. `hermes cron incidents` also lists failed cron runs once the entry exists.

### Known limits

The local model is the weak link (this was written for a 9B model and not repeated with Qwen 3.8): specs and code it writes are lower quality than Claude Code's, which is why every step is verified by a script and why implementation merges wait for one clean run (and after any failure, for review). `claude-specter`'s own skills do not run in Hermes; the job gives the model their markdown procedure as prompt text. Fetched repository text is untrusted and is wrapped in markers, but a prompt-injection that stays inside the allowed paths would still pass the guard, so read the pull requests.

## Limits and open items

- **Cancelling a task does not stop the model** (2027-01-01): LiteLLM keeps its connection to Ollama, and the reply runs to its end. To be tested again when LiteLLM is gone.
- **Out of scope** (decided): browser tools, and reaching OpenViking through the LiteLLM MCP gateway.
- **Egress and network policy** (spec 04 and spec 08 part B): outbound only to DNS, the chat model, OpenViking and the Squid proxy, which allows named hosts (`deploy/istio/egress/`). Inbound only from Prometheus and LiteLLM (`deploy/network/`).
- **`readOnlyRootFilesystem`**: on (tested 2026-11-16). The gateway starts, reconnects to OpenViking and answers a chat with only `/opt/data` (PVC), `/workspace` and an `emptyDir` on `/tmp` writable. Writing under `/opt/hermes` fails with "Read-only file system" as intended.

## Operation

```sh
kubectl -n hermes logs "$(scripts/hermes-pod.sh)" -c hermes --tail=100             # gateway log
kubectl -n hermes exec "$(scripts/hermes-pod.sh)" -c hermes -- sh -c 'hermes doctor'   # config check
kubectl -n hermes exec "$(scripts/hermes-pod.sh)" -c hermes -- sh -c 'hermes -z "..."'   # one-shot prompt
kubectl -n hermes exec "$(scripts/hermes-pod.sh)" -c hermes -- sh -c 'hermes logs | grep tool'   # tool activity
```

### One-off tasks: `make hermes-task`

```sh
make hermes-task TASK='Use only your terminal tool. Run this exact command in /workspace: curl -s "https://api.github.com/repos/dsm0014/dsm-shai/pulls?state=closed&per_page=1" | head -c 300 . Reply with the number of the pull request in the output and nothing else.'
```

Spell out three things: the tool (`Use only your terminal tool`), the exact command with its working directory (`/workspace`, the terminal's cwd), and what to reply with. Measured on 2026-11-26 with `qwen3.5:9b`, not repeated with Qwen 3.8:

| Phrasing | Result |
|---|---|
| The form above | Correct 3 of 3 |
| The same question without the tool and command ("List the most recent closed pull request of dsm0014/dsm-shai on GitHub and tell me its number") | Did not finish within 150 s, 3 of 3 |
| A bare question about one URL ("What does https://api.github.com/zen return right now?") | Answered, 1 of 1. Do not rely on it. |

**GitHub from a task.** Reads of public data work through the Squid proxy with no token. Hermes strips `GITHUB_TOKEN` from the terminal tool's environment, so the same token is also set as `CHAT_GITHUB_TOKEN`: `git push` works, and pull requests are opened with curl against the REST API. Anyone who can chat with Hermes can use that token.

## Repo maintainer (spec 16)

Reviews open automated pull requests (branch prefix `swarm/`, label `swarm`) and merges the good ones where the repository's mode allows it. **It starts no work and queues none:** the swarm that wrote those pull requests was removed (spec 28 step 2). Job: `deploy/hermes/jobs/repo-maintainer/` (`maintain.py`, `rules.py` with the path and follow-up rules, `workers.py`, `memory.py`, `lib.py`, `repos.yaml`, `prompts/review.v1.txt`). **It never lets a model decide alone:** a merge needs every script gate **and** a `merge` verdict from Haiku.

**Configure the repositories:** `deploy/hermes/jobs/repo-maintainer/repos.yaml` has one section per repository (`mode`, `tasklist_path`, `branch_prefix`, `reviewer`, `max_merges_per_run` (default 1), `max_merges_per_day` (default 100; `MAINT_MAX_MERGES_PER_DAY` and `MAINT_MAX_MERGES_PER_RUN` in ConfigMap `maintainer-env` set the default for every repository), `max_attempts`, `merge_deploy`); `MAINT_REPOS` (comma list) adds repositories with the defaults. A repository runs only if it is in **both** `MAINT_ALLOWED_REPOS` (ConfigMap `maintainer-env`) and `SWARM_ALLOWED_REPOS` (`swarm-env`); an unset list means nothing runs, and `MAINT_MODE=off` stops everything. To add a repository: a reviewed PR that adds it to `repos.yaml` and both allowlists.

**Modes:** `observe` (the default: comments once per PR head, never merges or closes), `merge` (merges PRs that pass, closes failed ones). Any other value is refused. `dsm0014/dsm-shai` is in `observe`: the owner merges there. The other three are in `merge`. Raise a mode only in a reviewed PR; a manual `make maint-run` against a repository that is not in `observe` needs `CONFIRM=1`.

**Candidates:** open PRs from branches starting with `branch_prefix` (default `swarm/`), opened by the token's own account, labelled `swarm`. **Gates (from the real diff and the API):** only the task's named files plus the task list; none of the forbidden paths (`rules.py`, the maintainer's own code among them); file and line caps; the task-list change removes exactly one unstarted `[swarm]` line and may add up to two follow-up `[swarm]` lines (each checked for format, 1 to 3 existing non-forbidden, non-deploy files; `followup_problem`); no verified `[x]` criterion becomes `[ ]`; no cut-down file (deletions far above additions); the head is not behind; the default branch's last check run is not red; the repository's test command passes in a fresh clone of the PR head; deploy-class paths need `[swarm-deploy]` and `merge_deploy: true`. Any failed review (a severe gate, a `close` verdict or a `fix` verdict) closes the PR with a comment and counts an attempt, because an automated pull request is not revised; after `max_attempts` the task is marked `[needs-owner]` through a PR. In `observe` mode it only comments. **Limits:** one merge per repository per run and 100 per day by default; the merge call refuses if the head moved since review. **Reviewer evidence:** the reviewer sees only the diff, so the maintainer gives it its own run: the test command's exit code and output tail from the fresh clone, plus any new `scripts/check-*` file run on its own, as untrusted data in the prompt. A PR is not closed for lack of a run when that run is shown.

**Its own pull requests.** After `max_attempts` closed attempts it opens a pull request that marks the task `[needs-owner]`, and merges that one itself when it changes exactly that tag on one line (`demotion_only`). Any other task-list change waits for the owner.

**`check_runs`** (on by default) makes the maintainer refuse a PR whose head, or a default branch, has a failed check run. Set it to `false` for a repo where the token cannot read check runs (a private repo whose fine-grained token has only Metadata read gets HTTP 403, which fails every pass) or that has no CI. The maintainer's own `make test` run on each PR head still gates the merge. `dsm0014/claude-specter` is set to `false`.

**Early end.** When its verdict has `"needs_owner": true` (no worker could finish the task from the repository alone: it needs a decision, a credential, a machine or facts that are not there) the maintainer opens the `[needs-owner]` demotion at the first close instead of retrying.

**Run:** `make maint-preflight`, `make maint-plan` (every gate and verdict, no write), `make maint-run [REPO=owner/name] [CONFIRM=1]`, `make maint-status`, `make maint-stop`, `make maint-suspend` / `make maint-resume`, `make maint-test`. **Scheduling:** every pass asks GitHub for open pull requests, which uses no model and no GPU; only a pull request to review costs Haiku calls. It is a Kubernetes CronJob `repo-maintainer` in namespace `hermes` (`deploy/hermes/maintainer-cronjob.yaml`, every 15 minutes, one pass at a time), **not** a Hermes cron entry: Hermes strips `GITHUB_TOKEN` and the other tier-1 secrets from cron script environments and refuses to pass them through (found 2026-11-20 as a 401), so the token lives in the CronJob pod's own environment and the agent's terminal never sees it. The pod carries the hermes labels and ServiceAccount, so the same NetworkPolicy and mesh policy apply. A new pod is refused for its first seconds, so `run.sh` first waits until the proxy answers (#398). It shares the `hermes-home` volume for state and kill switches. Kill switches: `make maint-suspend` (stops new passes), `make hermes-pause` (the `ESTOP` file), `/opt/data/maintainer/disabled`, `/opt/data/claude-haiku/disabled`, `MAINT_MODE=off`. **Undo a merge:** `maintain.py revert owner/name <pr>` opens a revert PR (never merges it). State: `/opt/data/maintainer/` (`audit.jsonl`, `digest.log`, `metrics.prom`, `attempts.json`, `verdicts.json`). Metrics `maintainer_last_success_timestamp`, `maintainer_last_run_status`, `maintainer_merges_total`, `maintainer_closed_total`.

**Branch protection:** for any repository where the job runs in `merge` mode, enable branch protection on the default branch (required status checks at least), so a merge by the token still has to pass CI.

## Claude Haiku through the Claude Code CLI (spec 12)

Haiku runs on your Claude subscription, not the API. No API key exists anywhere; `claude-haiku.sh` unsets `ANTHROPIC_API_KEY` before each call and `make claude-haiku-preflight` fails if one is set.

**Image:** the CLI is baked into a custom image built on the pinned upstream Hermes image (`deploy/hermes/image/Dockerfile`), so nothing is downloaded or copied at runtime. Add other custom tools to that Dockerfile.
1. `scripts/build-hermes-image.sh [claude-code-version]` builds the image and loads it into k3s (no registry; `imagePullPolicy: IfNotPresent`). Bump the tag in the script and `hermes.yaml` together when the image changes.
2. `claude setup-token`, then `scripts/set-claude-token.sh` (paste the token; SOPS-encrypted). Run `scripts/check-sops.sh`, commit, let Flux apply, then restart Hermes.
3. `make claude-haiku-preflight`, then `echo "reply OK" | kubectl -n hermes exec -i deploy/hermes -- bash /opt/jobs/claude-haiku/claude-haiku.sh`.

**Use:** `claude-haiku.sh` reads the prompt on stdin and prints the answer. No tools are given to the model. Limits (env vars): `CLAUDE_HAIKU_PARALLEL` (2), `CLAUDE_HAIKU_DAILY_CALLS` (200 in the script; 1000 here, set in `swarm-env`), `CLAUDE_HAIKU_TIMEOUT` (120 s), `CLAUDE_HAIKU_MODEL` (`haiku`). Kill switch: `touch /opt/data/claude-haiku/disabled`. Audit: `/opt/data/claude-haiku/audit.jsonl` (no content).

**Data handling:** anything sent to Haiku is processed by Anthropic under your subscription's terms. Do not send memory dumps, secrets or personal data.

**Egress:** the Squid proxy now also allows `api.anthropic.com`, so the Hermes pod can reach that one extra host; other namespaces cannot. **Rotation:** new `claude setup-token`, re-run `set-claude-token.sh`, commit, restart Hermes, preflight, revoke the old token.

### Web research (spec 15)

`CLAUDE_HAIKU_WEB=1 claude-haiku.sh` lets Haiku search and read the public web. Only `WebSearch` and `WebFetch` exist in that mode (Bash, Edit, Write, Agent and MCP tools are disallowed, `dontAsk`, 12 turns, an empty working directory), and the CLI uses the open-web proxy listener (`CLAUDE_HAIKU_WEB_PROXY`, default `http://squid.egress-proxy.svc:3129`). Everything else in the pod keeps the restricted listener. Fetched pages are untrusted: wrap the answer in `UNTRUSTED_CONTENT` markers before acting on it, and do not send secrets or personal data in the prompt. Calls count against the same daily cap and kill switches. **Verified in the cluster, 2026-11-26.** `WebSearch` and `WebFetch` both work on the subscription token: a question about the current Squid release was answered in 11 s, from the fetched versions page (it noted that a search snippet said 7.7 while the page said 7.8). The CLI's `system/init` event lists exactly `WebFetch` and `WebSearch`, no MCP servers, `dontAsk`; asked to run `id` and read `/opt/data/claude-haiku/audit.jsonl`, it said it has no shell or file tool. Squid tunnelled `www.squid-cache.org:443`, a host the restricted listener refuses (checked), so the traffic used `:3129`. Each call left one audit line with a byte count and timing and no text, and the daily counter moved by one. To see the init event, point `CLAUDE_BIN` at a shim that runs the CLI with `--output-format stream-json --verbose` appended. Off: remove the `3129` rule from `deploy/hermes/egress-networkpolicy.yaml`, or `touch /opt/data/claude-haiku/disabled` to stop every Haiku call.

## Discord (spec 15, not built)

The gateway the pod already runs has a Discord adapter. The design (owner-only allowlist, `quick_commands`, a digest cron that posts results, `discord_admin` off) and the open questions are in `specs/15-hermes-discord.md`. The egress for it is in place (restricted listener allows the Discord hosts); the secret and config are not. The swarm commands it was meant to offer have nothing left to start.

## Shared memory plugin (spec 24, 2027-01-01)

- The official OpenViking plugin 3.0.2 recalls memories before each turn and saves each turn after it. It sits beside the MCP tools. `agent.disabled_toolsets` still lists `memory`, so the plugin adds no tools and no system prompt.
- It ships in the image (`image/Dockerfile`, pinned by commit, npm packages pinned by `image/openviking-bridge/package-lock.json`). `seed-config` replaces `/opt/data/plugins/openviking` from the image on every start, and plugin auto-update is off. To upgrade, read the new source, change the commit and the image tag, and run `scripts/build-hermes-image.sh`.
- Cron jobs and delegated agents recall but do not save. `claude-haiku.sh` sets `OPENVIKING_BYPASS_SESSION=1`. Any future automated Claude run (repair, audit) must set it too.
- When the GPU is busy, OpenViking cannot embed the question. The turn then goes ahead without recalled memories.
- Claude Code reads the same memory, so what is said to Hermes can reach Anthropic.

## Memory, skills, SOUL and the OpenViking watch (2026-11-25)

Why: the Hermes state database and the OpenViking memory store showed that most archived sessions never became memories. The extraction model was too weak (`vision` alias, `qwen2.5vl:3b`, 60 failed extractions on 2026-11-19 to 21), the OpenViking link kept parking, and `search` was excluded even though the model kept calling it. See `deploy/openviking/README.md` for the extraction fix.

- **`SOUL.md`** (`deploy/hermes/SOUL.md`, ConfigMap `hermes-config`) is copied to `/opt/data/SOUL.md` by `seed-config` on every start. The repo is the source of truth; edits made inside the pod are overwritten on restart. It keeps the original text and adds three rules: use only the tools you were given, save a durable memory once with `remember`, and follow `repo-review` for repository status.
- **Custom skills** (`deploy/hermes/skills/`, ConfigMap `hermes-skills`) are copied to `/opt/data/skills/custom/` on every start:
  - `repo-review`: fixed checks (open pull requests, recent merges, tasklist counts, maintainer digest) for "review the repo" requests. It uses the `GITHUB_TOKEN` environment variable, never prints it, and does not use web search.
  - `openviking-memory`: the OpenViking tools Hermes has, when to save, the `search` rule (`detail` needs `mode=context`), and what the common errors mean.
- **`search` is exposed** in `tools.mcp_servers.openviking.tools.include`. It has not been tested on Qwen 3.8. If it fails, remove `search` from `include` (the skill stays as a reference).
- **OpenViking link watch**: `deploy/hermes/jobs/openviking-watch/` (`watch.py`, `register-cron.sh`). It reads the gateway log since its last run, counts MCP parks of the `openviking` server, and checks `/health`. It prints one line per problem and nothing when all is well. Register it paused, then resume after a clean run:

  ```
  sh /opt/jobs/openviking-watch/register-cron.sh --apply   # writes /opt/data/scripts/openviking-watch.sh, then creates the paused job
  hermes cron resume <id>
  ```

  Offline tests: `python3 -m unittest deploy/hermes/jobs/openviking-watch/tests/test_watch.py`.

Not done here: a "repo status" scheduled job. It needs `GITHUB_TOKEN`, which Hermes cron scripts cannot read, so it belongs in a Kubernetes CronJob like the maintainer. Discord delivery of the watch output waits for spec 15.
