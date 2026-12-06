# Tracking a repository

This runbook covers adding a repository to the swarm.

## Prerequisites

1. Enable branch protection on `main` before anything else. The swarm must not be able to push directly to `main`.

## Task list

The repository needs a task list at `.specter/tasklist.md`.

Each task is a checkbox line. The markers have these meanings:

- `[ ]` means open.
- `[x]` means done.
- The `[swarm]` tag marks work for swarm workers.

A swarm task line has this form:

```
- [ ] [swarm] **Title:** change
```

## Allowlists

Add the repository to both allowlists in [deploy/hermes/kustomization.yaml](../deploy/hermes/kustomization.yaml):

1. `SWARM_ALLOWED_REPOS` in the `swarm-env` ConfigMap.
2. `MAINT_ALLOWED_REPOS` in the `maintainer-env` ConfigMap.

## Maintainer config

Add a section for the repository to [deploy/hermes/jobs/repo-maintainer/repos.yaml](../deploy/hermes/jobs/repo-maintainer/repos.yaml). The section sets:

- A `mode`, which is one of `observe`, `merge`, or `merge-and-run`.
- Caps, including a merges-per-day cap. Set this low to start.

## Testing

The maintainer runs `make test` on each pull request head. If the repository has no test command, the maintainer reports that instead of merging on the basis of tests.

## Rollout

Start with `mode: observe` and a low merges-per-day cap. Move to a more permissive mode only after the maintainer's behavior on the repository has been reviewed.

## Stopping

To stop tracking a repository, remove it from both allowlists in [deploy/hermes/kustomization.yaml](../deploy/hermes/kustomization.yaml): `SWARM_ALLOWED_REPOS` and `MAINT_ALLOWED_REPOS`.

## Currently tracked repositories

| Repo | Mode |
| --- | --- |
| dsm0014/dsm-shai | observe |
| dsm0014/dsm-realm | observe |
| dsm0014/claude-specter | observe |
