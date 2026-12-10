# Swarm operations

## 1. See what is happening

Run `make swarm-status` to see the last runs, whether a swarm is running, and Haiku calls today. Run `make maint-status` to see the maintainer's last pass and its mode.

## 2. Plan or run one task

- `make swarm-plan TASK=repo-work` is a dry run. It shows which task would be picked and spends nothing.
- `make swarm-run TASK=repo-work` runs it.
- `make maint-plan` is a maintainer dry run. It prints its verdicts and comments, and it merges and closes nothing.
- `make maint-run CONFIRM=1` runs one maintainer pass now. `CONFIRM=1` is required for a repository in a merge mode. Add `REPO=owner/name` to limit the pass to one repository.

## 3. Stop, from gentlest to strongest

- `make swarm-stop` ends a running swarm.
- `make maint-stop` ends a running maintainer pass.
- `make maint-suspend` stops future maintainer passes until `make maint-resume`.
- `make hermes-pause REASON="why"` is the emergency stop. It blocks new Hermes turns and cron runs. Lift it with `make hermes-resume`.

## 4. Kill switches in configuration

Each of these is changed by a reviewed pull request that Flux applies.

- `SWARM_REPO_WORK` in the `swarm-env` ConfigMap: any value other than `1` turns repository work off.
- A repository's mode in `deploy/hermes/jobs/repo-maintainer/repos.yaml`: `observe` stops merging.
- Removing a repository from `SWARM_ALLOWED_REPOS` and `MAINT_ALLOWED_REPOS`.

The Haiku wrapper also stops when its daily call cap (1000) is reached. The cap resets at 00:00 UTC.

## 5. Where the records are

The swarm's state directory `/opt/data/swarm` in the Hermes pod holds these records.

- `audit.jsonl`: one append-only line per run.
- `digest.log`: one human-readable line per event.
- `runs/RUN-ID/steps`: each step's output. Read it to diagnose a failed run.

Resolve the pod name with `scripts/hermes-pod.sh`, because the pod name changes when Flux recreates the pod.

## 6. What a closed swarm pull request means

A closed swarm pull request means the reviewer or `make test` rejected it. The swarm never force-pushes. It tries again with a new pull request. After three closed attempts, the maintainer opens a pull request that marks the task `[needs-owner]`. Only one swarm pull request per repository is open at a time.
