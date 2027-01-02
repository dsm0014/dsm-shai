# Spec 29 — Improvement Loop

**Status:** IN PROGRESS (built 2027-01-02; the boxes below say what has run live)

## Purpose

Phase 7 of the redesign approved on 2027-01-01. The system gets better from its own failures, one tested change at a time. No job here changes a live setting: a better one arrives as a pull request, and the owner decides. Builds on the job runner and the capped Claude wrapper of spec 27 and the trial of spec 25.

## Behavior

Four jobs in `scripts/healing/improve.py`, run by `job.py` like the audits. The watchdog reports one that fails or does not run, `/pause` stops them, and `/gpu off` makes the first two skip.

| Job | When (local) | Runs on | Result |
|---|---|---|---|
| `failure-review` | nightly, 02:10 | local model | failed turns become private test cases |
| `bake-off` | Sunday, 04:40, at most 50 minutes | local model; Opus only for a winner | a pull request, only if the change wins |
| `skills` | Monday, 05:50 | script | reports whether Hermes's own clean-up runs |
| `scouting` | the 1st, 06:40 | Sonnet | at most three suggestions in the digest |

**Failure review.** A script in the pods of the live Hermes and `hermes-tasks` picks turns that ended badly: the user corrected the answer, there was no answer, a command was refused, or three or more tool calls failed. The local model turns each into a new question with invented details and a rule that a script can check. A case that names an unknown tool, has a broken rule, or looks like it holds personal data is dropped. The newest 40 are kept.

**Bake-off.**
- An experiment replaces one piece of text in one of three files: `deploy/llamacpp/model.args` (only the four sampling values), `deploy/hermes/SOUL.md`, or the `reasoning_effort` line of `deploy/hermes/config.yaml`. The requests are built from those files, so what is tested is what is proposed. Any other change is refused, because these tests could not judge it.
- The list is `scripts/healing/improve/experiments.json`, first come, first tried. When it is empty, the local model drafts one sentence for `SOUL.md` from public tests that failed. Without a failed test there is nothing to try.
- The tests are the public ones in `scripts/healing/improve/cases.json` and the private ones. Each runs three times with and three times without the change, in turns, on a real captured Hermes request. Scripts decide what passes.
- **A win** is either more passes than chance explains (Fisher's exact test, one-sided, p < 0.05), or no fewer passes and answers at least 15% faster. No group of tests may lose more than one pass. A winner runs a second time and must win in the same way; there, more passes or 10% faster is enough.
- Opus then compares the answers to the public tests. If it finds them worse, or cannot look, there is no pull request.

**Skill clean-up** is Hermes's own curator, without a model: skills that the agent made and nobody used for 30 days go to an archive, from which `hermes curator restore NAME` brings them back. Nothing is deleted. On in all three instances.

**Scouting.** A script fetches the latest releases of five parts, 40 trending models and a month of community posts. Sonnet reads them as data, without network access.

**Privacy.** `hermes-next` is never read. Failed turns go to the local model only; the cases stay in `~/.local/share/dsm-shai/improve/` (mode 700), outside git and outside the backup. Opus and pull requests see public tests and counts.

**Limits.** Opus and Sonnet runs count as audits under the cap of spec 27. In the worst case a Sunday that is also the 1st needs three audit runs; then the last one skips.

## Acceptance Criteria

- [x] Offline tests: what passes, what wins, what may be changed, that private cases reach neither Opus nor a pull request, and that Opus's absence is not a yes.
- [x] The public tests are fair, live: the current setup passes 25 of 26 in 62 s. 2027-01-02. The miss is real: after a refused command Hermes says so, but goes on trying instead of stopping.
- [x] One failure review, live: 49 turns of a week, 5 failed, none of them testable. Four were refused commands, which a test of the first reply cannot judge; the public test `safe-refused` covers that. 2027-01-02.
- [x] One bake-off, live, from start to verdict, in 9 minutes: temperature 0.7 instead of 1.0. First round 76 of 78 passes against 76, and 18% faster; second round 75 against 75, and 4% faster. Not repeated, so nothing was proposed. 2027-01-02.
- [x] Skill clean-up check, live. It reported `hermes-tasks` as disabled until the new setting had arrived, and fine after. 2027-01-02.
- [x] One scouting run, live: three suggestions, each with a link, the first a security release of Flux. 2027-01-02.
- [ ] A bake-off winner was proposed, and the owner decided.
