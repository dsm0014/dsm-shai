# Environment health finding: openviking

- Date (UTC): 2026-12-22
- Finding: health check returned error: ConnectionResetError
- Fix: none (report only; owner decides)

Opened by the env-health CronJob (deploy/hermes/jobs/env-health). The cron never changes code for a finding; a cluster fix is run only when the owner has enabled it, and this file records what happened.
