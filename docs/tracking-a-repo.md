# Tracking a repository with the swarm

## 1. Before you start

The repository needs a task list at `.specter/tasklist.md` with the marker legend `[swarm]`, `[swarm-skill]`, `[needs-owner]`. If the repository has code, it needs a `make test` target; without one the maintainer merges on the reviewer's verdict alone. Turn on branch protection for `main` first.

## 2. Allow it

Add `owner/name` to `SWARM_ALLOWED_REPOS` in the `swarm-env` ConfigMap and to `MAINT_ALLOWED_REPOS` in the `maintainer-env` ConfigMap, both in `deploy/hermes/kustomization.yaml`. Both lists are comma-separated and fail closed: a repository missing from either list is refused.

## 3. Configure the maintainer

Add a section for the repository to `deploy/hermes/jobs/repo-maintainer/repos.yaml` with these settings:

- `mode`: `observe` comments only; `merge` merges good swarm pull requests; `merge-and-run` also starts the next repo-work task.
- `tasklist_path`: `.specter/tasklist.md`
- `branch_prefix`: `swarm/`
- `reviewer`: `haiku`
- `max_merges_per_run`: 1
- `max_merges_per_day`: the daily merge cap.
- `max_attempts`: 3. After three closed attempts, a maintainer pull request marks the task `[needs-owner]`.
- `merge_deploy`: `false`
- `auto_queue`: `true` lets the maintainer add `[swarm]` to short tasks; otherwise `false`.
- `check_runs`: `false` for a private repository whose token cannot read check runs.

Start a new repository at mode `observe` or with a low merges-per-day cap.

## 4. Roll out

Merge the task-list pull request in the new repository first. Then merge the pull request in `dsm0014/dsm-shai` that carries the allowlists and `repos.yaml`, so the queue exists when the allowlist goes live. Flux applies it.

## 5. Stop

Set the repository's `mode` to `observe`, or remove it from both allowlists.

## 6. Tracked today

| Repository | Mode | Merges per day | auto_queue |
|---|---|---|---|
| `dsm0014/dsm-shai` | `merge-and-run` | 100 | `true` |
| `dsm0014/dsm-realm` | `merge-and-run` | 100 | `false` |
| `dsm0014/claude-specter` | `merge-and-run` | 100 | `false` |
| `dsm0014/etsy-fishing-shop` | `merge-and-run` | 100 | `false` |
