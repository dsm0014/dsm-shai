# Environment health finding: pods-hermes

- Date (UTC): 2026-12-10
- Finding: not Running or Completed: repo-maintainer-29947470-jhhzz (Error), repo-maintainer-29947485-28vch (Error)
- Fix: none (report only; owner decides)

Opened by the env-health CronJob (deploy/hermes/jobs/env-health). The cron never changes code for a finding; a cluster fix is run only when the owner has enabled it, and this file records what happened.
