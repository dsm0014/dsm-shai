# What runs on the PC outside the cluster

All of these are user services or timers, except the gateway forwarder. `systemctl --user list-timers` shows the next runs. Only the full test uses the chat model on the GPU: about 50 seconds, four times a day, after which the model stays loaded for 10 minutes.

| Unit | When | Section |
|---|---|---|
| `dsm-shai-heartbeat.timer` | every minute | Heartbeat |
| `dsm-shai-watchdog.timer` | every 5 minutes | Watchdog |
| `dsm-shai-job@<name>.timer` | 6 jobs, daily to monthly | Scheduled jobs |
| `dsm-shai-backup.timer` | 03:30 | Backup schedule |
| `dsm-shai-restore-drill.timer` | the 2nd, 05:10 | Restore drill |
| `claude-remote-control@dsm-shai.service` | always on | Claude Code Remote Control |
| `hermes-control.service` | always on | Hermes emergency commands |
| `dsm-shai-canary.service` | always on | Scheduled jobs (fire drill) |
| `tailscaled.service` | always on | Tailscale |
| `gateway-forward.service` (system) | always on | Gateway loopback forwarder |

# Backup schedule (systemd user timer)

Install on the WSL host (systemd must be enabled in `/etc/wsl.conf`, `[boot] systemd=true`):

```sh
mkdir -p ~/.config/systemd/user
cp scripts/systemd/dsm-shai-backup.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dsm-shai-backup.timer
loginctl enable-linger "$USER"        # lets the timer run while no session is open
```

The service runs `scripts/backup.sh` at 03:30 local time (plus up to 10 minutes of random delay). `Persistent=true` runs a missed run at the next start. Check runs with `systemctl --user list-timers dsm-shai-backup.timer` and `journalctl --user -u dsm-shai-backup.service`. The last successful run time is in `~/.local/state/dsm-shai/last-success`.

After the local backup, `scripts/offsite.sh` copies the new snapshots to the bucket named in `~/.config/restic/spaces.env` (spec 23). Its own result is in `offsite-last-success` and `offsite-last-result` beside that file. If only the copy fails, the service fails with exit code 3 and `last-success` is still updated. Run the copy again by hand with `bash scripts/offsite.sh`; it stops no workload.

The service path in `dsm-shai-backup.service` is absolute (`/mnt/c/Users/danth/Code/dsm-shai/...`). Edit it if the repository moves.

During each run, Hermes, OpenViking and Grafana are scaled to zero for about 1 to 4 minutes each, then restored. The models keep running.

# Restore drill (systemd user timer, monthly)

`dsm-shai-restore-drill.timer` runs `scripts/restore-drill.sh` on the 2nd of each month at 05:10. It restores the newest off-PC snapshots to a private temp dir, reads them, compares them with the local repository and removes the temp dir (about 30 s and 1 GB of temporary disk). Results are in `restore-drill-last-success` and `restore-drill-last-result` under `~/.local/state/dsm-shai/`.

```sh
cp scripts/systemd/dsm-shai-restore-drill.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dsm-shai-restore-drill.timer
```

# Heartbeat (systemd user timer, every minute)

`dsm-shai-heartbeat.timer` runs `scripts/heartbeat.sh`, which calls an outside monitor (spec 23). When the calls stop, the monitor messages you, even if the PC is off. Until the address is set, systemd skips the service without an error.

```sh
cp scripts/systemd/dsm-shai-heartbeat.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dsm-shai-heartbeat.timer
bash scripts/setup-heartbeat.sh      # asks for the monitor's ping URL, and sends the first call
```

Create the check first at a monitoring service (for example healthchecks.io): period 1 minute, grace time 10 minutes. The time of the last accepted call is in `~/.local/state/dsm-shai/heartbeat-last-success`.

# Watchdog (systemd user timer, every 5 minutes, spec 27)

`dsm-shai-watchdog.timer` runs `scripts/healing/watchdog.py`. It checks the cluster API, pods, CronJobs, Flux, the egress proxy, the model, disks, the graphics card, Remote Control, Telegram, the heartbeat, the age of both backups and of the restore drill. It tells "not configured" apart from "broken", and sends a message only for faults.

```sh
cp scripts/systemd/dsm-shai-watchdog.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dsm-shai-watchdog.timer
python3 -I scripts/healing/watchdog.py --show        # the last result; --dry-run checks now and changes nothing
```

**The switch for automatic repairs.** As installed, the watchdog only reports what it would do. This line turns repairs on; remove it to turn them off. No restart is needed.

```sh
echo HEAL_MODE=auto >> ~/.config/dsm-shai/healing.env      # on since 2027-01-02; bash scripts/heal.sh --mode shows the state
```

- Repairs: restart one of the services listed in `RESTARTABLE` (`scripts/healing/checks.py`), restart the Remote Control or emergency-command service, re-sync Flux. At most two per fault in six hours. Everything else is a message with the command to run.
- Nothing is restarted while a backup or restore drill runs, in the first 15 minutes after the PC starts, or while a file in `~/.local/state/dsm-shai/holds/` is younger than 12 hours. Anyone who needs quiet (a model benchmark) creates one: `mkdir -p ~/.local/state/dsm-shai/holds && echo "why" > ~/.local/state/dsm-shai/holds/<name>`.
- Every repair is logged in `~/.local/state/dsm-shai/heal.jsonl`.
- If the watchdog stops, the heartbeat stops too, so the outside monitor notices. To retire the watchdog, disable the timer and remove `~/.local/state/dsm-shai/watchdog.json`.

# Scheduled jobs (systemd user timers, specs 27 and 29)

One service template, `dsm-shai-job@.service`, runs `scripts/healing/job.py NAME`. One timer per job:

| Job | When (local) | What it does | Uses Claude |
| --- | --- | --- | --- |
| `security` | daily 06:20 | Secrets in the repo, git against the main checkout and the live cluster, new open ports, services, administrators and proxy rules, readable key files, installed units | no |
| `plan-use` | daily 23:20 | Automated Claude runs against the cap, runs that loop or never ended, Claude started outside the wrapper | no |
| `memory` | Sunday 09:10 | 20 sampled memories and all new preferences. **Off** until `MEMORY_AUDIT=on` | Sonnet |
| `full-test` | 01:10, 07:10, 13:10, 19:10 | A task for `hermes-tasks` that needs the model and its tools. With `FULLTEST_MEMORY=on`, once a day, also whether a fact told to the live Hermes is found from Claude Code | no |
| `digest` | daily 07:32 | The morning message: what is broken, repairs, backups, jobs, Claude runs, pull requests, what is not set up. Also sent while paused | no |
| `fire-drill` | the 3rd, 12:10 | Breaks two canaries and waits for the watchdog to repair them | no |
| `failure-review` | 02:10 | Turns failed turns of Hermes into private test cases, with the local model | no |
| `bake-off` | Sunday 04:40 | Tries one change against the saved tests; a winner becomes a pull request | Opus, for a winner |
| `skills` | Monday 05:50 | Looks whether Hermes's own skill clean-up runs | no |
| `scouting` | the 1st, 06:40 | New releases, models and setups: at most three suggestions | Sonnet |

Install the watchdog first; it reports failed and missed jobs.

```sh
install -m 644 scripts/systemd/dsm-shai-job@* scripts/systemd/dsm-shai-canary.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dsm-shai-canary.service
for j in security plan-use memory full-test fire-drill digest failure-review bake-off skills scouting; do systemctl --user enable --now dsm-shai-job@$j.timer; done
python3 -I scripts/healing/job.py security           # the first run writes down what is open now: read it
```

- The improvement jobs (spec 29) need one captured Hermes request: `python3 scripts/healing/improve.py --request FILE`. How to capture one is at the top of `scripts/bench-hermes-tools.py`. `improve.py --status` shows what was tried and what comes next.
- The two switches go into `~/.config/dsm-shai/healing.env`, one per line.
- Jobs, except the digest, are skipped while autonomous work is paused; the full test and the drill also while a backup or a model trial runs. `python3 -I scripts/healing/job.py --list` shows the last run of each.
- After a change that you made on purpose, `bash scripts/healing/accept-exposure.sh` accepts the new ports, services or proxy rules.

# Gateway loopback forwarder (system service)

The browser pages come in through the router in `deploy/web`, which has a fixed address inside the cluster (Service `front-door`, 10.43.178.34). WSL2 forwards Windows `localhost` only to sockets listening in WSL. `gateway-forward.service` runs `scripts/gateway-forward.py`, which listens on 127.0.0.1:80 and [::1]:80 and forwards to that address, so `http://realm.localhost` and `http://grafana.localhost` work from Windows.

- Runs as `dsm0014` with only `CAP_NET_BIND_SERVICE` (no global `ip_unprivileged_port_start` change), and systemd sandboxing.
- Loopback only: nothing is bound on the LAN.
- The script is installed as a root-owned copy under `/usr/local/lib/dsm-shai/`, because `/mnt/c` is writable from Windows. Re-run the install after changing the script.

Install (needs sudo once):

```sh
sudo install -D -m 755 scripts/gateway-forward.py /usr/local/lib/dsm-shai/gateway-forward.py
sudo install -m 644 scripts/systemd/gateway-forward.service /etc/systemd/system/gateway-forward.service
sudo systemctl daemon-reload && sudo systemctl enable --now gateway-forward
```

Check with `systemctl status gateway-forward` and `journalctl -u gateway-forward`. If the gateway Service is ever recreated with a new ClusterIP, set `Environment=GATEWAY_FORWARD_TARGET=<ip>:80` in the unit.

# Tailscale (user service, spec 21)

`tailscaled.service` runs Tailscale without root, in userspace networking mode, and publishes the ingress gateway to the tailnet over HTTPS. On the tailnet name only the realm answers (`deploy/web/default.conf`); Grafana does not. Any device in the tailnet can open the page and send its commands: there is no command token (`deploy/realm/README.md`). The binaries are the official static build from https://pkgs.tailscale.com/stable/ (check the published sha256) in `~/.local/bin`. They do not update themselves.

```sh
mkdir -p -m 700 ~/.local/share/tailscale
cp scripts/systemd/tailscaled.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now tailscaled
alias ts='tailscale --socket=$XDG_RUNTIME_DIR/tailscaled.sock'
ts up --hostname=dsm-shai --accept-dns=false      # prints a login link
ts serve --bg http://127.0.0.1:80                 # needs gateway-forward.service (above)
ts serve status                                   # shows the https://<name>.ts.net address
```

- Do not use `tailscale funnel`: it publishes to the internet.
- **Limit the open ports.** In userspace mode, tailscaled forwards an incoming tailnet connection on any port to the same port on WSL's 127.0.0.1. Loopback-only services are therefore reachable from your other tailnet devices. Restrict this node to port 443 in the tailnet access controls.

# Claude Code Remote Control (user service, spec 24)

`claude-remote-control@<repo>.service` runs `claude remote-control` in `/mnt/c/Users/danth/Code/<repo>`, so the Claude app can open sessions in that repository. One instance per repository, starting with `dsm-shai`.

```sh
install -m 644 scripts/systemd/claude-remote-control@.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now claude-remote-control@dsm-shai
bash scripts/remote-control-status.sh dsm-shai    # one JSON line; exit 0 = healthy
```

Before adding a repository, run `claude` in that folder once and accept the trust question: the service has no terminal to ask on. Use the `/mnt/c/Users/danth/Code` spelling (trust is stored per path).

- **Sessions never start in the main checkout.** `--spawn worktree --no-create-session-in-dir` gives each one a worktree under `.claude/worktrees/`. The price: stopping the service archives its sessions in the app.
- **Permission prompts stay on** (`--permission-mode default`). Do not add a flag that skips them.
- **Plan login only.** The unit drops API key, token and provider variables. Log in with `claude auth login`; `login_expires_at` in the status line says when the login ends, and after that only a new login helps.
- **Restarts.** It restarts 20 seconds after any exit, including Claude Code's own exit after about 10 minutes without network. After a clean restart it serves again in about 5 seconds. After a hard kill, claude.ai holds the folder for up to about 3 minutes ("already served by a terminal"); the service retries until it gets it back.
- It opens no port. Session transcripts are stored by Anthropic while connected. Turn on **Require trusted devices** in the Claude account settings.

Linger (`loginctl enable-linger`, above) lets it start without an open terminal.

# Hermes emergency commands (user service, spec 26)

`hermes-control.service` runs `scripts/hermes-control-runner.py`. It keeps one `kubectl exec` open to the `hermes-next` pod and runs one of six fixed scripts in `scripts/control/` when the owner types `/status`, `/fix`, `/gpu off`, `/gpu on`, `/pause` or `/undo` in the chat. It needs the user's kubeconfig and `gh` login. Install it after `hermes-next` is running:

```sh
cp scripts/systemd/hermes-control.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now hermes-control
```

Check with `systemctl --user status hermes-control`. Every request is logged in `~/.local/state/dsm-shai/control.jsonl`. While the service is stopped, the chat answers that the runner is not connected and nothing is done.

# WSL keep-alive (a Windows task)

WSL powers the Debian distro off when its last login session closes, and that stops k3s and every pod. `windows/install-keepalive.ps1` registers the Windows scheduled task `WSL-Debian-KeepAlive`, which keeps a session open from logon. Check it with `wsl.exe -l -v`: Debian should be Running after a closed terminal. A Windows restart or `wsl --shutdown` still stops everything.
