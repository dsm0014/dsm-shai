#!/usr/bin/env bash
# Owner script (spec 23): connect a Telegram bot to the host messages (scripts/notify.sh) and to Alertmanager. Run it in a terminal.
# First, in Telegram, message @BotFather, send /newbot and keep the token it gives you. This script then:
#   1. asks for the token (not shown, never printed),
#   2. finds your chat id: you send the bot a one-time code, and only the private chat with that code is accepted,
#   3. writes ~/.config/dsm-shai/telegram.env (mode 600) and sends a test message,
#   4. encrypts the same two values for the cluster with SOPS and opens a pull request. Alertmanager delivers once it is merged.
# Usage: scripts/setup-telegram.sh      (run again to replace the bot)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONF="${TELEGRAM_ENV_FILE:-$HOME/.config/dsm-shai/telegram.env}"
API="${TELEGRAM_API_BASE:-https://api.telegram.org}"   # the tests point this at a fake server
TREE="${SETUP_TREE:-}"                                 # the tests write here instead of opening a pull request
WAIT_S="${WAIT_S:-300}"
SECRET=deploy/secrets/alertmanager-telegram.sops.yaml
say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
for t in curl python3 sops git; do command -v "$t" >/dev/null || die "$t is not installed"; done
[ -n "$TREE" ] || command -v gh >/dev/null || die "gh is not installed"
umask 077

# The token goes to curl on stdin, so it is never in a command line. Prints Telegram's JSON answer.
call() { printf 'url = "%s/bot%s/%s"\n' "$API" "$token" "$1" | curl -sS -K - --max-time 40 || die "cannot reach Telegram"; }
field() { python3 -I -c '
import json, sys
what, code = sys.argv[1], sys.argv[2]
try: d = json.load(sys.stdin)
except ValueError: sys.exit("Telegram sent an answer that is not JSON")
if not d.get("ok"): sys.exit("Telegram refused: " + str(d.get("description")))
if what == "bot": print(d["result"]["username"])
if what == "chat":
    ids = {m["chat"]["id"] for u in d["result"] for m in [u.get("message") or {}]
           if m.get("chat", {}).get("type") == "private" and (m.get("text") or "").strip() == code}
    if len(ids) == 1: print(ids.pop())' "$1" "${2:-}"; }

say "Paste the bot token from @BotFather (nothing is shown while you paste), then press Enter."
IFS= read -rs token; echo
token="$(tr -d '[:space:]' <<<"$token")"
[[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || die "that does not look like a bot token (digits, a colon, then a long code)"
bot="$(call getMe | field bot)" || die "the token was not accepted"

code="$(python3 -I -c 'import secrets; print(secrets.randbelow(900000) + 100000)')"
say "Bot found: @$bot"
say "On your phone, open https://t.me/$bot, press Start, then send this code: $code"
chat=""; end=$((SECONDS + WAIT_S))
while [ -z "$chat" ]; do
  [ "$SECONDS" -lt "$end" ] || die "no message with the code arrived. Nothing was changed; run the script again"
  chat="$(call 'getUpdates?timeout=10' | field chat "$code")" || die "cannot read the bot's messages (is another program using this bot?)"
  [ -n "$chat" ] || sleep 2
done
say "Chat found."

mkdir -p "$(dirname "$CONF")"
tmp="$(mktemp "$CONF.XXXXXX")"
printf 'TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\n' "$token" "$chat" > "$tmp"
mv -f "$tmp" "$CONF"
say "Wrote $CONF"
bash "$ROOT/scripts/notify.sh" info "Test message from dsm-shai" "Messages from this PC reach you. Cluster alerts follow when the pull request is merged." \
  || die "the test message was not delivered"
say "Test message sent."

# ---- the same values for Alertmanager, as SOPS ciphertext
branch=""
if [ -z "$TREE" ]; then
  branch="secrets/alertmanager-telegram-$(date +%Y%m%d%H%M%S)"
  TREE="$ROOT/.claude/worktrees/telegram-secret"
  [ ! -e "$TREE" ] || die "$TREE is left over from an earlier run. Remove it with: git worktree remove --force $TREE"
  git -C "$ROOT" fetch -q origin main
  git -C "$ROOT" worktree add -q "$TREE" -b "$branch" origin/main
fi
enc="$(printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: alertmanager-telegram\n  namespace: monitoring\ntype: Opaque\nstringData:\n  bot-token: "%s"\n  chat-id: "%s"\n' "$token" "$chat" \
  | sops --encrypt --config "$TREE/.sops.yaml" --filename-override "$SECRET" --input-type yaml --output-type yaml /dev/stdin)"
case "$enc" in *"$token"*) die "encryption failed";; *ENC\[*) ;; *) die "encryption failed";; esac
(umask 022; printf '%s\n' "$enc" > "$TREE/$SECRET")
list="$TREE/deploy/secrets/kustomization.yaml"
grep -q 'alertmanager-telegram' "$list" || printf '  - alertmanager-telegram.sops.yaml\n' >> "$list"
say "Wrote $SECRET (encrypted)"
[ -n "$branch" ] || exit 0

cd "$TREE"
bash scripts/check-sops.sh
git add "$SECRET" deploy/secrets/kustomization.yaml
git commit -qm "Add the Telegram credentials for Alertmanager (SOPS ciphertext)"
git push -qu origin "$branch"
gh pr create --head "$branch" --title "Turn on Telegram delivery for cluster alerts" \
  --body "Adds the Secret \`alertmanager-telegram\` as SOPS ciphertext (spec 23). Written by \`scripts/setup-telegram.sh\`."
cd "$ROOT"
git worktree remove "$TREE"
git branch -qD "$branch"
say "Merge that pull request. Cluster alerts arrive a few minutes later; to test them, see deploy/monitoring/README.md."
