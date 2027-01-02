# Putting a repository under the maintainer

The repo maintainer checks automated pull requests (branch prefix `swarm/`, label `swarm`) with fixed gates, a test run and a review, and merges the good ones. It starts no work.

1. **Before you start.** Turn on branch protection for `main`. Add a task list at `.specter/tasklist.md`. If the repository has code, it needs a `make test` target; without one, the maintainer merges on the gates and the reviewer's verdict alone.
2. **Allow it.** Add `owner/name` to `MAINT_ALLOWED_REPOS` (ConfigMap `maintainer-env`) and to `SWARM_ALLOWED_REPOS` (`swarm-env`), both in `deploy/hermes/kustomization.yaml`. Both lists fail closed: a repository missing from either one is refused.
3. **Configure it.** Add a section to `deploy/hermes/jobs/repo-maintainer/repos.yaml`:
   - `mode`: `observe` only comments; `merge` merges good pull requests and closes the others. Start with `observe`.
   - `max_merges_per_day`: start low, such as `1`. `max_merges_per_run`: `1`.
   - `max_attempts`: after this many closed attempts, a maintainer pull request marks the task `[needs-owner]`.
   - `merge_deploy`: `false` leaves manifests to the owner.
   - `check_runs`: `false` for a private repository whose token cannot read check runs.
4. **Stop it.** Set `mode` to `observe`, or remove the repository from both lists. `make maint-suspend` stops every repository.

| Repository | Mode | Merges per day |
|---|---|---|
| `dsm0014/dsm-shai` | `observe` | none |
| `dsm0014/dsm-realm` | `merge` | 100 |
| `dsm0014/claude-specter` | `merge` | 100 |
| `dsm0014/etsy-fishing-shop` | `merge` | 100 |
