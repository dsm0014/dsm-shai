---
name: track-repo
description: Put another GitHub repository under the dsm-shai swarm and repo maintainer: allowlists, repos.yaml section, task list seeding, merge order and activation check. Use when asked to track, onboard or add a repo to the swarm, or to raise its mode or merge cap.
---

# Track a repo

Docs: `docs/writing-swarm-tasks.md`, `deploy/hermes/jobs/repo-maintainer/repos.yaml` (comments), spec 16.

## Steps

1. **Seed the target repo first.** Its default branch needs `.specter/tasklist.md` (move any `TASKS.md` there; the swarm reads only that path) with 3-10 `[swarm]` tasks, each naming exactly one backticked file. Put a test runner first (lint script, then a `Makefile` `test` target): a repo with no test command is merged on review alone. In claude-specter, `/swarm-queue <repo>` does this. Merge it before step 3.
2. **Add the repo to `repos.yaml`** with `mode`, `tasklist_path: .specter/tasklist.md`, `branch_prefix: swarm/`, `reviewer: haiku`, `max_merges_per_run: 1`, `max_merges_per_day`, `max_attempts: 3`, `merge_deploy: false`, `auto_queue`.
   - New repos start `observe` unless the owner has said `merge-and-run`; raise a mode only in a reviewed PR.
   - Private repo with a token that has only Metadata read: `check_runs: false` (check-runs return 403); `make test` still gates each PR head.
3. **Add it to both allowlists**: `SWARM_ALLOWED_REPOS` (ConfigMap `swarm-env`) and `MAINT_ALLOWED_REPOS` (`maintainer-env`), or it is refused. One PR; merge after the target's task-list PR.
4. **Run `make test`** (maintainer tests cover repos.yaml parsing), open the PR.
5. **Activate:** after merge, `flux reconcile source git flux-system` then `flux reconcile kustomization hermes`; confirm the new revision matches `origin/main`, then `make maint-preflight` (every configured repo passes both allowlists) and `make swarm-plan TASK=repo-work` (the picker resolves one file per task).
6. **Watch the first pass** with `make maint-status`. "Merged" is not "live" until the cluster is on the new revision.

## Gotchas seen

- Engine reading a file the repo lacks (e.g. `Makefile`) fails every pass; fix with a regression test, not a per-repo workaround.
- A demoted prerequisite task makes every later dependent task fail; hand-write it.
- Do not set `merge-and-run` without the owner's say-so.
