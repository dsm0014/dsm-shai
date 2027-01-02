# Hermes 1.1.3 beside the live Hermes (spec 26)

Two instances of Hermes 1.1.3 run beside the live Hermes 0.23.1 (`deploy/hermes/`), which keeps its data and its work: the repo maintainer and the memory it shares with Claude Code.

| | `hermes-next` (private chat) | `hermes-tasks` (delegated tasks) |
|---|---|---|
| Who talks to it | the owner, over Telegram once it is on | Claude Code, with `.claude/skills/ask-hermes/` |
| Where its answers go | stay on this PC and in Telegram | to Anthropic |
| Volume | `hermes-next-home`, with the copied old sessions | `hermes-tasks-home`, started empty |
| Memory | its own OpenViking account, `hermes-private` | none |
| Secrets | its model key, the private memory key, the Telegram bot | its model key, its API key |
| API | answers only its own health probes; the key is random on every start | on the pod's loopback, for `ask-hermes` |

They share no volume, Secret or process, so a delegated task cannot read a private chat, whatever it is told to do. Turning off a search tool would not do that: a task has a shell. `tests/test_split.py` refuses a change that mixes the two, and `scripts/hermes-privacy-check.sh` proves it on the cluster.

What this does not cover: Claude Code on this PC has `kubectl`, and with it can open any pod. The skill forbids reading `hermes-next`; the permission prompt is the guard. Telegram itself also sees the messages of a bot chat.

| File | What it is |
|---|---|
| `image/` | The pinned upstream image (tag and digest) plus two patches. `check_patch.py` runs in the build and fails it when upstream changes. |
| `seed/` | The one-time copy of the live data, the start script, and the registration of scheduled jobs |
| `control/` | The emergency commands: a Hermes plugin and the pod's end of the request channel |
| `jobs/` | Scheduled jobs, registered paused |
| `config.yaml` | Shared settings, joined on every start with `config-chat.yaml` or `config-tasks.yaml`; git wins |
| `SOUL.md`, `SOUL-tasks.md` | The persona of each instance |
| `hermes-next.yaml`, `tasks.yaml` | The two deployments |

## First start and updates

1. Load the image **before** merging a change of its tag: `bash scripts/build-hermes-next-image.sh`. There is no registry, and the pod uses `imagePullPolicy: Never`, so without this it waits in `ErrImageNeverPull` and nothing else breaks.
2. After the merge Flux creates the volumes and the pods. In `hermes-next`, the init container `seed-data` copies the live data while the live pod runs, and writes `.seeded-from-live.json`. Later starts skip the copy. `kubectl -n hermes logs deploy/hermes-next -c seed-data` shows the row counts and the names it left behind.
3. Install the host's end of the emergency commands: `scripts/systemd/README.md`, "Hermes emergency commands".

Left behind on purpose: credentials, pairings, plugins, caches, and the swarm, maintainer and realm folders. In the copy, every scheduled job is paused, open task-board tasks are blocked, and requests or messages in flight are dropped, so nothing runs twice.

**Backup:** both volumes are in the nightly backup (`scripts/backup.sh`, tags `hermes-next` and `hermes-tasks`), encrypted before they leave this PC. Each app is stopped for a moment while its volume is read.

## Secrets

| Secret | Keys | Made by |
|---|---|---|
| `hermes-next` | `litellm-key` (alias `hermes-next`, model `chat` only) | in git, encrypted |
| `hermes-private-openviking` | `openviking-key` of the account `hermes-private` (spec 24) | in git, encrypted |
| `hermes-tasks` | `litellm-key` (alias `hermes-tasks`, model `chat` only), `api-key` | in git, encrypted |
| `hermes-telegram` | `bot-token`, `user-id`, `changed` (the time of the last change) | the owner, below |

The host reads the API key of `hermes-tasks` from `~/.config/dsm-shai/hermes-tasks.env` (mode 600, one line `HERMES_TASKS_API_KEY=...`). To write that file again on a PC with the age key, without showing the key:

```sh
(umask 077; sops -d --extract '["stringData"]["api-key"]' deploy/secrets/hermes-tasks.sops.yaml \
  | sed 's/^/HERMES_TASKS_API_KEY=/' > ~/.config/dsm-shai/hermes-tasks.env)
```

`deploy/litellm/key-reconcile/keys.json` holds the model allowlist. The LiteLLM keys themselves were made once with `/key/generate`; after a rebuild of the LiteLLM database, make them again with the values from the Secrets.

## Turn Telegram on

Off until the Secret `hermes-telegram` exists; the log line `telegram: off` says so. The owner runs one script in a terminal on the PC and merges the pull request it opens:

```sh
scripts/setup-telegram.sh
```

It asks for the bot token, finds the owner's chat id with a one-time code, and writes the credentials for the host messages, the cluster alerts and this chat. In a private chat the chat id is the user id, so the same two values serve all three. It adds this chat only while spec 26 has the box for `scripts/hermes-privacy-check.sh` ticked. If that check ever fails, untick the box and delete the Secret's file from git.

After the merge the container notices the Secret and restarts itself within about ten minutes. Run the script again to renew the token or to change the bot; that restarts it too. While hermes-next uses a bot, the script does not read that bot's messages: it takes the known id from the encrypted Secret, for which the PC needs the age key.

- Only that user id is answered. Anybody else gets no reply at all, and groups are off. A token without a valid id leaves Telegram off.
- A risky command shows a prompt. Only a yes from the owner runs it; no answer in 5 minutes counts as no.
- **One bot can serve both alerts and this chat.** Telegram allows one program per bot to *read* messages (`getUpdates`; a second reader gets error 409), and any number to *send*. So Alertmanager and `scripts/notify.sh`, which only send, can use the same bot while hermes-next reads. Nobody else may read: do not give this token to the live Hermes, and do not set a webhook on the bot. Senders share the limit of about one message per second per chat.

## Emergency commands

`/status`, `/fix`, `/gpu off`, `/gpu on`, `/pause` and `/undo` use no model, and work while a task runs or Hermes is paused. **`/gpu off` and `/gpu on` do nothing yet:** they answer "not available yet" until spec 25 is built.

```mermaid
flowchart LR
  owner["Owner types /gpu off"] --> plugin["Plugin in the pod<br/>writes one fixed word"]
  plugin --> relay["relay.py in the pod"]
  runner["Host runner<br/>(hermes-control service)"] -- "opens kubectl exec" --> relay
  relay -- "id and word" --> runner
  runner -- "checks the word, runs its own script" --> script["scripts/control/gpu-off.sh"]
  script -- "text" --> runner
  runner -- "reply" --> relay
```

The pod has no rights and cannot open this connection. A model that was tricked can at most write one of the six words, which the runner limits in number, logs, and reports through `scripts/notify.sh`. The contract for the scripts is in spec 26.

These commands act on the PC. Hermes's own pause is per instance: `/pause off` and `hermes pause` in `hermes-next` do not touch `hermes-tasks`.

Hermes's own versions of three commands stay reachable with an argument: `/pause off` lifts Hermes's own pause, `/undo 1` drops the last exchange, `/status full` shows the session.

## Move to llama.cpp

The model address is one setting: `HERMES_MODEL_BASE_URL` in `kustomization.yaml`. Put the `/v1` address of llama-server there. The address must also be reachable: add its namespace and port to both rules in `networkpolicy.yaml`, and the service accounts `hermes-next` and `hermes-tasks` to that namespace's AuthorizationPolicy. `context_length` in `config.yaml` is 65536, which must not be more than the server's context per slot.

## Scheduled jobs and the task board

The live Hermes has two cron entries, `swarm-example` and `swarm-repo-work`. Both are paused there and stay paused in the copy. Their scripts were removed with the swarm (spec 28 step 2), so they can never run again. The work that really recurs, the repo maintainer, runs as a Kubernetes CronJob of the live deployment and is not duplicated.

| Job | Here | Why |
|---|---|---|
| `openviking-watch` | committed in `jobs/`, registered paused | The one check that fits 1.x cron: no model, no token. Resume: `hermes cron list`, then `hermes cron resume <id>` in the pod. |
| `nightly-specter` | not carried over | It needs a GitHub token, which this pod does not get. |
| `swarm-example`, `swarm-repo-work` | copied, paused | The swarm is gone (spec 28 step 2). Leave them paused or remove them with `hermes cron remove <id>`. |

The 1.x task board (`hermes kanban`) is meant to take the place of the swarm's queue. It does not replace the repo maintainer, which needs merge gates and a GitHub token. The board starts no workers now (`kanban.dispatch_in_gateway: false`).

## Is it in daily use?

`bash scripts/hermes-next-gate.sh` prints the progress of the one-week gate from the tasks that were really handed over.

## Remove it

Delete `clusters/dsm-shai/hermes-next.yaml` from git and its line in the kustomization there. Flux removes both pods; the volumes stay (`prune: disabled`).
