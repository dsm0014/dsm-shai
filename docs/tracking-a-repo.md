# Tracking a repository with the swarm

## 1. Before you start
Turn on branch protection for `main` first. Then add a task list at `.specter/tasklist.md` with the marker legend `[swarm]`, `[swarm-skill]`, and `[needs-owner]`. If the repository has code, it also needs a `make test` target. Without one, the maintainer merges on the reviewer's verdict alone.

## 2. Allow it
Add the repository as `owner/name` to `SWARM_ALLOWED_REPOS` in the `swarm-env` ConfigMap, and to `MAINT_ALLOWED_REPOS` in the `maintainer-env` ConfigMap. Both are in `deploy/hermes/kustomization.yaml`. Both lists are comma-separated and fail closed: a repository missing from either list is refused.

## 3. Configure the maintainer
Add a section for the repository to `deploy/hermes/jobs/repo-maintainer/repos.yaml` with these settings:
- `mode`: `observe` comments only; `merge` merges good swarm pull requests; `merge-and-run` also starts the next repo-work task.
- `tasklist_path`: `.specter/tasklist.md`
- `branch_prefix`: `swarm/`
- `reviewer`: `haiku`
- `max_merges_per_run`: `1`
- `max_merges_per_day`: the daily merge cap for this repository. This runbook does not set a default. For a new repository, use a low value such as `1`.
- `max_attempts`: `3`. After three closed attempts, a maintainer pull request marks the task `[needs-owner]`.
- `merge_deploy`: `false`
- `auto_queue`: `true` lets the maintainer add `[swarm]` to short tasks.
- `check_runs`: `false` for a private repository whose token cannot read check runs.

Start a new repository at `mode` `observe`, or with a low `max_merges_per_day` cap.

## 4. Roll out
Merge the task-list pull request in the new repository first, so the queue exists. Then merge the pull request in `dsm0014/dsm-shai` that carries the allowlists and `repos.yaml`. Flux applies it. This order means the queue exists when the allowlist goes live.

## 5. Stop
To stop the swarm for a repository, set its `mode` to `observe`. Or remove the repository from both `SWARM_ALLOWED_REPOS` and `MAINT_ALLOWED_REPOS`.

## 6. Tracked today
| Repository | Mode | Merges per day | auto_queue |
|---|---|---|---|
| `dsm0014/dsm-shai` | `merge-and-run` | 100 | `true` |
| `dsm0014/dsm-realm` | `merge-and-run` | 100 | `false` |
| `dsm0014/claude-specter` | `merge-and-run` | 100 | `false` |
| `dsm0014/etsy-fishing-shop` | `merge-and-run` | 100 | `false` |
