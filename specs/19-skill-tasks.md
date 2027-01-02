# Spec 19 — Skill Tasks (Haiku with the owner's Claude Code skills)

> **Removed 2027-01-01 (spec 28 step 2).** The engine, its jobs and its make targets are gone; the text below is history. Delegated tasks go to Hermes 1.x (spec 26).

**Status:** REMOVED (was IN PROGRESS)

> Number 18 is reserved for the proposed image-generation spec (`.specter/tasklist.md`, section 0c), which has no file yet.

## Purpose

Let a task-list item be done by Haiku, from the first attempt, following one of the owner's Claude Code skills (the `claude-specter` repo: `/new-spec`, `/do-spec`, `/ingest-specter` and the rest), instead of going through the local model first. The marker is `[swarm-skill]` or `[swarm-skill:<name>]`. Depends on specs 12 (Haiku wrapper), 13 (swarm engine), 14 (repo work) and 16 (repo maintainer).

## Behavior

**Why a skill is not run.** The Haiku wrapper gives the model no tools (`--tools ""`, spec 12), by design: Haiku never gets a shell, files or the network beyond its prompt. A Claude Code skill is a procedure that uses Bash, git worktrees and subagents, so installing the skills for the CLI would either do nothing (no tools) or break that boundary. Instead the skill's **text** is used as instructions for the content Haiku writes, and the engine stays the only actor: it clones, branches, applies the file blocks, runs the tests, commits and opens the pull request, exactly as for `[swarm]` tasks. What a skill assigns to tools or to the user (creating a worktree and branch, reading the repository, committing, asking a question, launching subagents) is done by the engine or skipped, and the instruction says so. Running a skill with real tools would need a sandbox (no network, a scratch directory, an allowlist of tools) and its own spec and owner decision; it is out of scope here.

**The marker**
- `- [ ] [swarm-skill:new-spec] **Spec for X:** write `specs/12-x.md` ...`. The name is `^[a-z0-9][a-z0-9-]{0,40}$` and picks a skill from the skills repo. `[swarm-skill]` without a name is a Haiku-only task with no skill text. A malformed name is skipped as a bad marker.
- Eligibility is the same as for `[swarm]` (spec 14): unstarted, not `[needs-owner]`, outside the excluded headings, backticked file paths, first in file order. The backticked paths are the only files it may touch, and the caps, forbidden paths, tests and one-open-PR rule are unchanged. The skill text cannot widen any of them, because the engine enforces them on the real diff.
- The maintainer treats the markers as `[swarm]` ones: its task-list gate accepts the removed line, and a task that fails `max_attempts` times is turned into `[needs-owner]`. `auto_queue` never adds a skill marker, and the swarm's follow-up lines are always plain `[swarm]`.

**Routing: straight to Haiku**
- The planner and every file step are tagged `hard`, so they go to Haiku on the first attempt. The local model never runs for a skill task, and the "two closed attempts, then Haiku" ladder (spec 14 amendment) does not apply. With `SWARM_ORCHESTRATOR=chat` (local only) a skill task is skipped with a digest line, never run locally.
- A skill task may use up to `SWARM_SKILL_MAX_HAIKU` (default 14) Haiku calls: the planner and up to six file steps with their retries. The daily cap and parallel limit of spec 12 still apply.

**Skill source** (`deploy/hermes/jobs/swarm/skills.py`)
- `SWARM_SKILLS_REPO` (ConfigMap `swarm-env`, `dsm0014/claude-specter`) names the skills repository. Unset refuses named skill tasks.
- It is fetched **read-only** with the pod's existing git credentials through the restricted Squid listener (GitHub), shallow, into the cache `SWARM_SKILLS_DIR` (default `/opt/data/specter-skills`, on the Hermes data volume), and refreshed when older than `SWARM_SKILLS_MAX_AGE` (3600 s) at the start of a skill task. If a refresh fails the old cache is used and the PR says "stale cache"; with no cache the task is skipped with a digest line and the queue moves to the next task. `make swarm-skills-sync` refreshes the cache; `make swarm-skills-sync SKILL=<name>` also checks one skill loads.
- Only `.claude/skills/<name>/SKILL.md` and `.claude/agents/specter/<name>/*.md` are read, after the name check and a real-path check that refuses a symlink leaving the cache. Frontmatter is dropped. A skill over `SWARM_SKILL_MAX_CHARS` (12000) is refused. Workers never write the cache and get no token.
- The skills repo is private and this repository is public, so skill text is never copied into this repository.

**What Haiku receives.** Each file step's instruction gets, after the task text, a block naming the skill and its commit, saying that it must follow the skill for the content it produces, that it has no tools and the engine does everything the skill gives to tools or to the user, and that it must reply only with the complete new file in one fenced file block; then the skill text between `=== SKILL INSTRUCTIONS ===` and `=== END SKILL INSTRUCTIONS ===` (an end marker inside the skill text is removed). Repository text and maintainer comments stay untrusted as before.

**Observability.** The audit entry records `skill` and `skill_sha`; the digest says "skill task; Haiku is the worker"; the PR body says "Skill: <name> at <commit>. Haiku wrote the files." and adds "(stale cache)" when it applies.

## Acceptance Criteria

- [x] The picker accepts `[swarm-skill]` and `[swarm-skill:<name>]`, reads the name, flags the task Haiku-only, and skips a malformed name as a bad marker; the usual eligibility rules still apply (`test_pick_task.py`, `SkillMarkers`, 6 tests).
- [x] A skill task runs the planner and the file step on Haiku and never the local model (0 local, 2 Haiku calls), the skill and agent text reach the Haiku prompt between the delimiters, the audit entry and PR body name the skill and commit, and a plan naming a file the task does not name is refused (`test_repo_work.py`, `SkillTask`).
- [x] A local-only orchestrator, an unset `SWARM_SKILLS_REPO` and an unreachable skills source each skip the task with a digest line, push nothing, and let the next eligible task run (`SkillTask`).
- [x] An unnamed skill task needs no skills repo and still uses only Haiku; a dry run reads no skills, calls no worker and shows `haiku_only` and every step tagged `hard` (`SkillTask`).
- [x] The skill source loads a skill without frontmatter and with its agent prompts, rejects bad and traversing names, refuses a symlink out of the cache, uses a fresh cache without fetching and refreshes an aged one, falls back to a stale cache and says so, fails with no cache and no source, and enforces the size limit (`test_skills.py`, 10 tests).
- [x] The maintainer's gate accepts a removed skill task line and the demotion turns both skill markers into `[needs-owner]` and leaves a marker in the middle of a line alone (`test_gates.py`, `SkillMarkers`).
- [x] The task-list lint, the status script and the kustomization (`skills.py`, `SWARM_SKILLS_REPO`) know the markers; `make check` passes.
- [x] Live: `make swarm-skills-sync` cloned the private skills repo into `/opt/data/specter-skills` in the pod through the proxy (2026-12-07, commit `e453691b1a`), and `make swarm-skills-sync SKILL=<name>` loaded all five skills (`new-spec` 4176 characters, `do-spec` 4212, `review-spec` 4533, `ingest-specter` 7005, `ask-specter` 4364, all under the 12000 limit) and failed cleanly for an unknown name. Found and fixed on the way: `skills.py` had to be added to the explicit mount lists of the Hermes Deployment and the maintainer CronJob (a new check, `scripts/check-swarm-mounts.py`, now catches this), and `kubectl exec deploy/hermes` could pick a maintainer pod (`scripts/hermes-pod.sh`).
- [ ] Live: one `[swarm-skill:<name>]` task completes in the cluster, opening a PR whose audit entry shows no local calls, and the maintainer reviews it like any other.
