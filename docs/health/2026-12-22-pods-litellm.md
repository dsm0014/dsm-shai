# Environment health finding: pods-litellm

- Date (UTC): 2026-12-22
- Finding: not Running or Completed: litellm-key-reconcile-29965830-md7j9 (Error), litellm-key-reconcile-29965860-wdlsp (Error), litellm-key-reconcile-29965890-8mvs5 (Error)
- Fix: none (report only; owner decides)

Opened by the env-health CronJob (deploy/hermes/jobs/env-health). The cron never changes code for a finding; a cluster fix is run only when the owner has enabled it, and this file records what happened.
