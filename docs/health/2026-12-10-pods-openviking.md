# Environment health finding: pods-openviking

- Date (UTC): 2026-12-10
- Finding: not Running or Completed: openviking-extraction-watch-29946615-ng8g4 (Error), openviking-extraction-watch-29946975-6rd94 (Error), openviking-extraction-watch-29947335-87fbf (Error), openviking-extraction-watch-29947695-47szw (Error), openviking-extraction-watch-29948055-hgpkv (Error)
- Fix: none (report only; owner decides)

Opened by the env-health CronJob (deploy/hermes/jobs/env-health). The cron never changes code for a finding; a cluster fix is run only when the owner has enabled it, and this file records what happened.
