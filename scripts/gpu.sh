#!/usr/bin/env bash
# Free the GPU for a game, and give it back (spec 25).
#   scripts/gpu.sh off      unload the chat model and keep it unloaded until "on"
#   scripts/gpu.sh on       let it load again (about half a minute)
#   scripts/gpu.sh status   is it off, is the model loaded, how much GPU memory is used
#
# How: "off" creates the file gpu-off in ~/models, which the server (deploy/llamacpp, Deployment chat) mounts. Its readiness probe fails
# while that file exists, so the Service sends it no requests, and its start script waits. "on" removes the file. Nothing is scaled, deleted
# or suspended, so there is no drift for Flux to undo, and the state survives a restart of the pod or the PC.
# While off: chat and memory extraction fail, and the Flux stage "llamacpp" reports not ready. Embeddings run on the CPU and go on.
# A reply that is being written when you run "off" is cut. ~/.local/state/dsm-shai/gpu-off tells the watchdog (spec 27) that this is on
# purpose. Exit: 0 done, 1 not fully done (the text says what), 2 usage.
set -uo pipefail
KUBECTL=${KUBECTL:-kubectl}
WAIT=${WAIT:-60}      # longest wait for the server to let go
POLL=${POLL:-2}
SMI=${SMI:-$(command -v nvidia-smi || echo /usr/lib/wsl/lib/nvidia-smi)}
STATE=${STATUS_DIR:-$HOME/.local/state/dsm-shai}/gpu-off
FLAG=${MODELS_DIR:-$HOME/models}/gpu-off

in_pod() {
  local p; p=$($KUBECTL -n llamacpp get pod -l app.kubernetes.io/name=chat --field-selector=status.phase=Running -o name 2>/dev/null | head -1)
  [ -n "$p" ] || return 1
  timeout 30 $KUBECTL -n llamacpp exec "$p" -c chat -- "$@" 2>/dev/null
}
gated() { $KUBECTL -n llamacpp get deploy chat -o jsonpath='{.spec.template.spec.containers[0].readinessProbe.exec.command}' 2>/dev/null | grep -q gpu-off; }
# "running", "stopped", or nothing when the pod cannot be asked.
server() { in_pod sh -c 'pidof llama-server >/dev/null && echo running || echo stopped'; }
gpu_line() { "$SMI" --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>/dev/null | sed 's/^/gpu: /' || true; }

rc=0
case ${1:-} in
  off)
    mkdir -p "$(dirname "$STATE")" && touch "$STATE"
    touch "$FLAG" || { echo "could not write $FLAG" >&2; exit 1; }
    gated || { echo "the readiness probe of llamacpp/chat does not know gpu-off; is this version deployed?" >&2; rc=1; }
    start=$SECONDS
    # The container ends with its server, starts again and then waits for "on". So "cannot be asked" is normal for a few seconds.
    until [ "$(server)" = stopped ]; do
      if [ $((SECONDS - start)) -ge "$WAIT" ]; then echo "the chat server still runs, or cannot be asked, after ${WAIT} s" >&2; rc=1; break; fi
      in_pod sh -c 'kill $(pidof llama-server)'
      sleep "$POLL"
    done
    gpu_line
    [ $rc = 0 ] && echo "GPU off. Turn it back on with: scripts/gpu.sh on" ;;
  on)
    rm -f "$FLAG" "$STATE" || exit 1
    echo "GPU on. The model loads now." ;;
  status)
    [ -e "$FLAG" ] && state=off || state=on
    echo "GPU for the chat model: $state; server: $(server || echo unknown)"
    gated || echo "the readiness probe does not know gpu-off; \"off\" would not hold"
    gpu_line ;;
  *) sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
exit $rc
