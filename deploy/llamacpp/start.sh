#!/bin/sh
# Start the chat server with the arguments of model.args (comments and line breaks allowed there). While /models/gpu-off exists
# (scripts/gpu.sh off) it waits and holds no GPU memory.
while [ -e /models/gpu-off ]; do sleep 3; done
# shellcheck disable=SC2046  # one word per argument is wanted
exec /app/llama-server $(sed 's/#.*//' /etc/llama/model.args) --alias chat --host 0.0.0.0 --port 8080 --jinja --offline --no-webui --metrics
