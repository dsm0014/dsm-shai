# Tracking a repository

This runbook covers adding a repository to the swarm.

## 1. Prerequisites

1. Enable branch protection on `main` before anything else.
2. Do not continue to the next steps until branch protection is on.

## 2. Create the task list

1. The repository needs a task list at `.specter/tasklist.md`.
2. Use these markers:
   - `- [ ]` means not started.
   - `- [x]` means done.
   - `[swarm]` tags work the swarm may pick up.
   - `**Title:**` gives the bold short title of each item.

## 3. Add the repository to the allowlists

1. Open [kustomization.yaml](../deploy/hermes/kustomization.yaml).
2. Add the repository to `SWARM_ALLOWED_REPOS` in the `swarm-env` ConfigMap.
3. Add the repository to `MAINT_ALLOWED_REPOS` in the `maintainer-env` ConfigMap.

## 4. Add the maintainer config

1. Open [repos.yaml](../deploy/hermes/jobs/repo-maintainer/repos.yaml).
2. Add a section for the repository.
3. Set a `mode`. It must be one of:
   - `observe`
   - `merge`
   - `merge-and-run`
4. Set the caps for the repository.
5. Start with a low merges-per-day cap, such as `1`.

## 5. Testing

1. The maintainer runs `make test` on each pull request head.
2. If the repository has no test command, the maintainer reports that and does not merge.

## 6. Stopping

To stop tracking a repository, remove it from both `SWARM_ALLOWED_REPOS` and `MAINT_ALLOWED_REPOS`.

## 7. Tracked repositories

| Repository | Mode |
| --- | --- |
| dsm0014/dsm-shai | observe |
| dsm0014/dsm-realm | observe |
| dsm0014/claude-specter | observe |

All three are in `observe` mode as the safe starting mode. Confirm each mode against [repos.yaml](../deploy/hermes/jobs/repo-maintainer/repos.yaml) before relying on it.
