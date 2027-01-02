# Spec 20 — Richer Task-List Workloads

**Status:** PLANNED (proposed 2026-12-07 from the owner's idea of more complex task-list workloads; nothing is built; five open decisions are listed at the end)

> Number 18 is still reserved for the proposed image-generation spec (`.specter/tasklist.md`, section 0c), which has no file yet.

> **2027-01-01 (spec 28 step 2):** this spec builds on the swarm, which was removed. Do not build it as written.

## Purpose

Let the swarm do work that is bigger than one prescriptive edit of one file, without giving up what makes it safe to leave running: one open pull request per repository, allowed paths, size caps, script-only verification, a maintainer review, and a Haiku that has no tools. Each capability below is small, separately switchable and added only after the one before it works live.

## What limits a task today

Read from `deploy/hermes/jobs/swarm/repo_work.py` on 2026-12-07, so a later change to the code means this list needs a second look:

- **One file per step.** A step edits exactly one of the task's backticked files and sees only that file (`check_plan`), plus a bounded recall of earlier outcomes for those files. It cannot read a spec, a neighbouring module or a test to match them.
- **Size.** At most 6 files a task (`SWARM_MAX_FILES`), at most 24000 characters in each (`SWARM_MAX_FILE_CHARS`), at most 300 changed lines (`SWARM_MAX_LINES`); a change that deletes more than half of a file, or keeps under 70% of it, is refused.
- **No execution by the worker.** Haiku runs with `--tools ""` (spec 12). The engine applies the files and runs the repository's test command once.
- **One swarm pull request at a time per repository.**
- **Order is file order.** The first eligible task is taken. "After the X task" is prose, not a rule: a prerequisite that the maintainer demoted to `[needs-owner]` left the tasks after it stuck (claude-specter's Makefile task, 2026-12-06).
- **A failing test ends the run.** The failure's last lines and the maintainer's reason for closing an earlier attempt are given to the next attempt, which runs a cycle later from a fresh clone. There is no repair within a run.
- **Follow-ups exist, but small.** The planner may add up to 2 `[swarm]` lines to the task list per run (`MAX_FOLLOWUPS`), the queue never exceeds 20 (`MAX_QUEUED`), each line is format-checked and names 1 to 3 existing files. A follow-up is never a skill task, and nothing records how far a chain has gone.

## Behavior

Five capabilities, in this order. Each has its own environment switch, off until its live check passes, its own offline tests first, its own pull request, and a line in the audit entry so a run can be explained afterwards. None of them widens the allowed paths, the caps, the one-pull-request rule or the verification.

### 1. Read-only context files

A task may name files that steps read but never write: a plain-text field `reads: path, path` (never in backticks, because every backticked path is writable). At most 4 files, 12000 characters each and 24000 in all. The files are given to the planner and every step as delimited untrusted input, the same way the skill text and the maintainer's reason are. The usual forbidden-path rules apply, a missing file skips the task with a digest line, and a context file can never appear in the diff. The audit entry gets `context` (the paths) and the pull request body lists them.

### 2. Task dependencies

A task may say `after: <exact title of another task>`. It is eligible only when no line with that title is still in the task list as `[swarm]`, `[swarm-skill]`, `[swarm-skill:name]` or unmarked. If the maintainer demotes the prerequisite to `[needs-owner]`, it demotes every task that names it in the same pull request, so the queue never stalls behind a task the swarm gave up on. A waiting task is skipped with the digest line `waiting for <title>`, like any other skipped task. A title that matches no line, or a cycle, skips the task with its own reason.

### 3. One repair round after a failing test

When the test command fails, the engine may run one repair round before giving up: the failing output (the last 2000 characters, redacted, untrusted, delimited) goes back to the same steps with the instruction to return the corrected whole file; the files are written again and the tests run again. One extra Haiku call per file, counted against the run's caps (`SWARM_SKILL_MAX_HAIKU` for a skill task). A second failure ends the run as today, and the failure reason still carries to the next attempt.

### 4. Follow-ups that are skill tasks, with a depth limit

A follow-up may carry a skill marker (`[swarm-skill:<name>]`, the name checked against the skills cache). Every queued follow-up gets `depth: N` in plain text, one more than the task that queued it (a task without the field has depth 0); a follow-up that would exceed depth 2 is not queued and gets a digest line. The queue cap and the format and path checks do not change.

### 5. A sandboxed Haiku with tools (not designed here)

Letting a worker run commands and read the repository would break the invariant of spec 12 that Haiku has no tools. It is listed so it is not rediscovered, and it needs its own spec and the owner's sign-off before any code: what is sandboxed and how (a separate pod with no credentials, no network except the model, a scratch clone, a time limit), what it may run, and what the engine still checks. Until then, a task that needs a worker to run something is `[needs-owner]`.

## Rules for all five

- The allowed paths come only from the task's backticked files; nothing added here can add one.
- Anything read from the repository, a skill, a test log or the task text that reaches a worker is delimited and untrusted, and cannot change the caps or the allowed paths, which the engine enforces after the worker has answered.
- A capability that is off behaves exactly as today, and its field in a task line is then ignored with a digest line, never half applied.
- Every capability is visible in the audit entry and the pull request body, and counted in `make swarm-status`.

## Acceptance Criteria

- [ ] Capability 1: a task with `reads:` shows the files to the planner and the steps, never writes them, refuses a missing or forbidden path, and records `context` in the audit entry (offline tests in `deploy/hermes/jobs/swarm/tests/`).
- [ ] Capability 2: a task with `after:` waits while its prerequisite is still queued; a demoted prerequisite demotes its dependents in the same maintainer pull request; a missing title and a cycle are skipped with a reason (swarm and maintainer tests).
- [ ] Capability 3: a failing test triggers exactly one repair round with the redacted tail, the extra calls count against the caps, and a second failure ends the run (offline test with a fake test command).
- [ ] Capability 4: a skill follow-up is queued with `depth`, and one beyond depth 2 is not (offline test).
- [ ] Each capability is off by default, behaves as today when off, and is switched on in the swarm ConfigMap only after its live check below.
- [ ] Live, for each capability that is switched on: one task that needs it completes in the cluster and the maintainer reviews its pull request like any other.
- [ ] Capability 5 has its own spec, and the owner's decision on it is recorded there.

## Open decisions for the owner

1. The syntax: `reads:` and `after:` as plain-text fields in the task line (proposed), or something else.
2. Whether the maintainer demotes dependents automatically (proposed) or only reports them.
3. Whether one repair round is enough, and whether it may use a stronger tier than the step did.
4. The depth limit for skill follow-ups (proposed 2) and whether `[swarm-skill]` follow-ups are wanted at all.
5. Whether capability 5 is wanted, and if so on which machine.
