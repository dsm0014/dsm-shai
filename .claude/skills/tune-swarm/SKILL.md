---
name: tune-swarm
description: Review why swarm attempts failed or were demoted and tune the knobs (task size, escalation to Haiku, max_attempts, needs_owner, caps) in the right place. Use when swarm PRs keep getting closed, tasks get demoted to [needs-owner], or the merge ratio is low.
---

# Tune the swarm

## How an attempt flows

1. The picker takes the first `[swarm]` task; `repo_work.py` plans one step per file.
2. `route.py` sends each step to the local worker unless the step is `hard` or has failed locally twice in the run (verifier failures only).
3. The maintainer reviews the PR with Haiku: merge, fix, close, or `needs_owner` (JSON `true` only).
4. After a task's closed unmerged PRs reach `SWARM_HAIKU_AFTER` (default 2), every step is tagged `hard` and Haiku writes the file. `max_attempts: 3` = local, local, Haiku, then `[needs-owner]`. `SWARM_ORCHESTRATOR=local-only` disables escalation. Haiku calls count against the daily cap (1000 via `CLAUDE_HAIKU_DAILY_CALLS` in swarm-env, script default 200; 8 per run).

## Procedure

1. Measure: merged / attempted swarm PRs per repo (`gh pr list --state all`), and read each closing reason.
2. Fix the cause at the right layer:
   - Content reasons (invented policy, empty placeholder, contradictions, wrong link style) -> the task is too big; rewrite shorter with the exact content inlined (`docs/writing-swarm-tasks.md`).
   - Traceback after the worker finished -> engine bug; add a regression test that fails without the fix.
   - 403 on check-runs -> `check_runs: false` or widen the token.
   - Task impossible from the repo alone -> mark `[needs-owner]` now.
3. Re-queue demoted tasks only after rewriting them; ones with prior closes go straight to Haiku, a third close demotes again.
4. Change knobs in a reviewed PR; run `make swarm-test` and `make maint-test`; reconcile Flux; watch the next passes. The reviewer prompt's `needs_owner` wording is only unit-tested, so check its first few real verdicts.
