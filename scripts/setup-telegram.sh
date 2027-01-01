#!/usr/bin/env bash
# Owner script (specs 23 and 26): connect one Telegram bot to everything here. Run it in a terminal on the PC.
# First, in Telegram, message @BotFather, send /newbot and keep the token it gives you. This script then:
#   1. asks for the token (not shown, never printed),
#   2. finds your chat id: you send the bot a one-time code, and only the private chat with that code is accepted,
#   3. writes ~/.config/dsm-shai/telegram.env (mode 600) for scripts/notify.sh and sends a test message,
#   4. encrypts the same two values with SOPS and opens ONE pull request with two Secrets: alertmanager-telegram (cluster alerts) and
#      hermes-telegram (the private chat with hermes-next). The second one only when spec 26 records that the privacy check passed.
# Merging that pull request turns both on.
# Only one program may read a bot's messages (getUpdates), and once it is on that is hermes-next. So when the bot is already the one in
# hermes-telegram, step 2 is skipped and the id is taken from that Secret (this needs the age key); nothing is read from Telegram.
# Usage: scripts/setup-telegram.sh      (run again to renew the token or to change the bot)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONF="${TELEGRAM_ENV_FILE:-$HOME/.config/dsm-shai/telegram.env}"
API="${TELEGRAM_API_BASE:-https://api.telegram.org}"   # the tests point this at a fake server
TREE="${SETUP_TREE:-}"                                 # the tests write here instead of opening a pull request
WAIT_S="${WAIT_S:-300}"
ALERTS=deploy/secrets/alertmanager-telegram.sops.yaml
CHAT=deploy/secrets/hermes-telegram.sops.yaml
CHECKED='- [x] `scripts/hermes-privacy-check.sh` ends with `Separated.`'   # this line in spec 26 opens the private chat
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
    if len(ids) == 1: print(ids.pop())
if what == "next": print(max([u["update_id"] for u in d["result"]], default=-1) + 1)' "$1" "${2:-}"; }

# The state that is merged, not the state of this checkout.
[ -n "$TREE" ] || git -C "$ROOT" fetch -q origin main || die "cannot reach GitHub"
merged() { if [ -n "$TREE" ]; then cat "$TREE/$1" 2>/dev/null; else git -C "$ROOT" show "origin/main:$1" 2>/dev/null; fi; }

say "Paste the bot token from @BotFather (nothing is shown while you paste), then press Enter."
IFS= read -rs token; echo
token="$(tr -d '[:space:]' <<<"$token")"
[[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || die "that does not look like a bot token (digits, a colon, then a long code)"
bot="$(call getMe | field bot)" || die "the token was not accepted"

say "Bot found: @$bot"
chat=""
if running="$(merged "$CHAT")" && [ -n "$running" ]; then
  # hermes-next may be reading its bot right now. A second reader would take messages away from it, so find out whether it is this bot.
  plain="$(sops --decrypt --input-type yaml --output-type json /dev/stdin <<<"$running" 2>/dev/null)" \
    || die "hermes-next already has a bot, and this PC cannot open that Secret to see which one (is the age key in ~/.config/sops/age/keys.txt?). Nothing was changed"
  chat="$(python3 -I -c '
import json, sys
d = json.load(sys.stdin)["stringData"]
if str(d["bot-token"]).split(":")[0] == sys.argv[1]: print(d["user-id"])' "${token%%:*}" <<<"$plain")" || die "the Secret hermes-telegram is damaged. Nothing was changed"
  unset plain
  [ -z "$chat" ] || say "hermes-next already uses this bot. Your chat id is known, so there is no code to send."
fi
if [ -z "$chat" ]; then
  code="$(python3 -I -c 'import secrets; print(secrets.randbelow(900000) + 100000)')"
  say "On your phone, open https://t.me/$bot, press Start, then send this code: $code"
  end=$((SECONDS + WAIT_S))
  while [ -z "$chat" ]; do
    [ "$SECONDS" -lt "$end" ] || die "no message with the code arrived. Nothing was changed; run the script again"
    updates="$(call 'getUpdates?timeout=10')"
    chat="$(field chat "$code" <<<"$updates")" || die "cannot read the bot's messages (is another program using this bot?). Nothing was changed"
    [ -n "$chat" ] || sleep 2
  done
  # Mark them as read, so that the code is not the first thing hermes-next answers.
  call "getUpdates?timeout=0&offset=$(field next <<<"$updates")" >/dev/null
fi
[[ "$chat" =~ ^[1-9][0-9]*$ ]] || die "that is not a private chat. Nothing was changed"
say "Chat found."

mkdir -p "$(dirname "$CONF")"
tmp="$(mktemp "$CONF.XXXXXX")"
printf 'TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\n' "$token" "$chat" > "$tmp"
mv -f "$tmp" "$CONF"
say "Wrote $CONF"
bash "$ROOT/scripts/notify.sh" info "Test message from dsm-shai" "Messages from this PC reach you. Cluster alerts follow when the pull request is merged." \
  || die "the test message was not delivered"
say "Test message sent."

# ---- the same values for the cluster, as SOPS ciphertext
spec="$(merged specs/26-hermes-1x.md || true)"
private=no; grep -qxF -- "$CHECKED" <<<"$spec" && private=yes
branch=""
if [ -z "$TREE" ]; then
  branch="secrets/telegram-$(date +%Y%m%d%H%M%S)"
  TREE="$ROOT/.claude/worktrees/telegram-secret"
  [ ! -e "$TREE" ] || die "$TREE is left over from an earlier run. Remove it with: git worktree remove --force $TREE"
  git -C "$ROOT" worktree add -q "$TREE" -b "$branch" origin/main
fi
list="$TREE/deploy/secrets/kustomization.yaml"
changed="$(date +%Y%m%dT%H%M%S)"   # hermes-next restarts when this differs from what it started with, so a renewed token needs no command
add_secret() {  # file, name, namespace, name of the id field
  local enc
  enc="$(printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: %s\n  namespace: %s\ntype: Opaque\nstringData:\n  bot-token: "%s"\n  %s: "%s"\n  changed: "%s"\n' "$2" "$3" "$token" "$4" "$chat" "$changed" \
    | sops --encrypt --config "$TREE/.sops.yaml" --filename-override "$1" --input-type yaml --output-type yaml /dev/stdin)"
  case "$enc" in *"$token"*) die "encryption failed";; *ENC\[*) ;; *) die "encryption failed";; esac
  (umask 022; printf '%s\n' "$enc" > "$TREE/$1")
  grep -qxF -- "  - ${1##*/}" "$list" || printf '  - %s\n' "${1##*/}" >> "$list"
  say "Wrote $1 (encrypted)"
}
add_secret "$ALERTS" alertmanager-telegram monitoring chat-id
files=("$ALERTS" deploy/secrets/kustomization.yaml)
if [ "$private" = yes ]; then
  add_secret "$CHAT" hermes-telegram hermes user-id
  files+=("$CHAT"); title="Turn on Telegram for cluster alerts and the private Hermes chat"
  what="the Secrets \`alertmanager-telegram\` (spec 23) and \`hermes-telegram\` (spec 26)"
else
  say "The private Hermes chat stays off: spec 26 does not record a passed privacy check. Run this script again once it does."
  title="Turn on Telegram delivery for cluster alerts"; what="the Secret \`alertmanager-telegram\` (spec 23)"
fi
[ -n "$branch" ] || exit 0

cd "$TREE"
bash scripts/check-sops.sh
git add "${files[@]}"
git commit -qm "$title (SOPS ciphertext)"
git push -qu origin "$branch"
gh pr create --head "$branch" --title "$title" \
  --body "Adds or renews $what as SOPS ciphertext. Written by \`scripts/setup-telegram.sh\`."
cd "$ROOT"
git worktree remove "$TREE"
git branch -qD "$branch"
say "Merge that pull request. Cluster alerts arrive a few minutes later; to test them, see deploy/monitoring/README.md."
[ "$private" = no ] || say "The private chat answers about ten minutes after the merge. Test it with /status."
