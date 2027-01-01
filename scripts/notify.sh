#!/usr/bin/env bash
# Send one message to the owner's Telegram from the host (spec 23). Needs no cluster, model or Hermes.
# Usage: scripts/notify.sh <info|warn|critical> <title> [body]
# Reads TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID from ~/.config/dsm-shai/telegram.env (mode 600). Without that file it
# logs the message, prints "telegram not configured" and exits 0. Exit 1 = configured, but the message was not delivered.
set -uo pipefail
CONF="${TELEGRAM_ENV_FILE:-$HOME/.config/dsm-shai/telegram.env}"
STATUS_DIR="${STATUS_DIR:-$HOME/.local/state/dsm-shai}"
API="${TELEGRAM_API_BASE:-https://api.telegram.org}"   # overridden only by the tests
LOG="$STATUS_DIR/notify.log"

level="${1:-}"; title="${2:-}"; body="${3:-}"
case "$level" in
  info) mark="INFO";; warn) mark="WARNING";; critical) mark="CRITICAL";;
  *) echo "usage: notify.sh <info|warn|critical> <title> [body]" >&2; exit 2;;
esac
[ -n "$title" ] || { echo "usage: notify.sh <info|warn|critical> <title> [body]" >&2; exit 2; }
umask 077
mkdir -p "$STATUS_DIR"
record() { printf '%s %s %s: %s\n' "$(date -Is)" "$1" "$level" "$(printf '%s' "$title${body:+ | $body}" | tr '\n' ' ' | cut -c1-500)" >> "$LOG"; }
value() { sed -n "s/^$1=//p" "$CONF" | tail -1 | tr -d "\"'\r"; }

if [ ! -r "$CONF" ]; then record not-configured; echo "telegram not configured"; exit 0; fi
token="$(value TELEGRAM_BOT_TOKEN)"; chat="$(value TELEGRAM_CHAT_ID)"
if [ -z "$token" ] || [ -z "$chat" ]; then record not-configured; echo "telegram not configured"; exit 0; fi

text="[$mark] $title"
[ -z "$body" ] || text+=$'\n\n'"$body"
# Telegram rejects messages over 4096 characters. The token goes to curl on stdin, never in its arguments.
# Retries cover refused connections and 5xx, not a wrong token.
reply="$(printf 'url = "%s/bot%s/sendMessage"\ndata-urlencode = "chat_id=%s"\n' "$API" "$token" "$chat" \
  | curl -sS -K - --max-time 20 --retry 3 --retry-connrefused --data-urlencode "text@"<(printf '%s' "${text:0:3800}") 2>&1)"
if grep -qE '^\{"ok": ?true' <<<"$reply"; then record sent; exit 0; fi
reply="${reply//"$token"/<token>}"
record "FAILED(${reply:0:200})"
echo "telegram delivery failed: ${reply:0:200}" >&2
exit 1
