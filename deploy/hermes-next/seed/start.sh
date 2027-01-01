#!/bin/sh
# Start the Hermes gateway (spec 26). Telegram is switched on only when the Secret hermes-telegram holds a bot token AND one numeric user
# id. A token without a valid id would let Hermes fall back to its own rules for strangers, so it is dropped (fail closed).
# The liveness probe compares this note with the mounted Secret, so adding or removing the Secret restarts the container within minutes.
[ -n "${TELEGRAM_OWNER_ID:-}" ] && echo yes > "${NOTE:=/tmp/telegram-secret}" || echo no > "${NOTE:=/tmp/telegram-secret}"
case "${TELEGRAM_OWNER_ID:-}" in
  ''|0*|*[!0-9]*) valid_id=no ;;
  *) valid_id=yes ;;
esac
if [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
  echo "telegram: off (Secret hermes-telegram does not exist yet)"; unset TELEGRAM_BOT_TOKEN
elif [ "$valid_id" = no ]; then
  echo "telegram: off (Secret hermes-telegram needs user-id: one number, digits only)"; unset TELEGRAM_BOT_TOKEN
else
  echo "telegram: on, one allowed user"
  export TELEGRAM_ALLOWED_USERS="$TELEGRAM_OWNER_ID" TELEGRAM_HOME_CHANNEL="$TELEGRAM_OWNER_ID"
fi
# The API server only answers the health probes here. Its key is made up on every start and told to nobody: delegated tasks must go to
# hermes-tasks, never to this instance with its private sessions.
API_SERVER_KEY="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"; export API_SERVER_KEY
unset TELEGRAM_OWNER_ID TELEGRAM_ALLOW_ALL_USERS GATEWAY_ALLOW_ALL_USERS
exec ${HERMES_GATEWAY_CMD:-/opt/hermes/docker/main-wrapper.sh gateway run}
