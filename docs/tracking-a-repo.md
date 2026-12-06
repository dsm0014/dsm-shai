<!-- docs/tracking-a-repo.md -->

# Tracking a Repository

This document outlines the steps to add a repository to the swarm.

## Prerequisites

The repository must include a task list at `.specter/tasklist.md` with the following marker legend:
- `- [ ]` means open
- `- [x]` means done

Tasks should follow this format:
`- [ ] [swarm] **Title:** change`

## Setup Steps

1. **Enable Branch Protection**
   Before any other configuration, enable branch protection on the `main` branch of the repository.

2. **Allowlists**
   Add the repository to the following allowlists in `../deploy/hermes/kustomization.yaml`:
   - `SWARM_ALLOWED_REPOS` in the `swarm-env` ConfigMap
   - `MAINT_ALLOWED_REPOS` in the `maintainer-env` ConfigMap

3. **Maintainer Configuration**
   Add a section to `../deploy/hermes/jobs/repo-maintainer/repos.yaml` with the following fields:
   - `mode` (one of: `observe`, `merge`, or `merge-and-run`)
   - `caps` (start with a low `merges-per-day` cap)

4. **Behavior**
   The maintainer will run `make test` on each pull request head. If no test command exists, it will report this.

## Stopping Tracking

To remove a repository from tracking:
1. Remove it from both allowlists in `../deploy/hermes/kustomization.yaml`.
2. Remove its section from `../deploy/hermes/jobs/repo-maintainer/repos.yaml`.

## Currently Tracked Repositories

The following repositories are currently tracked by the swarm:
- [dsm0014/dsm-shai](https://github.com/dsm0014/dsm-shai) (mode: `observe`)
- [dsm0014/dsm-realm](https://github.com/dsm0014/dsm-realm) (mode: `observe`)
- [dsm0014/claude-specter](https://github.com/dsm0014/claude-specter) (mode: `observe`)
