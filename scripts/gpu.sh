#!/usr/bin/env bash
# Free the GPU for a game, and give it back (spec 25).
#   scripts/gpu.sh off      unload every model and keep it unloaded until "on"
#   scripts/gpu.sh on       let models load again (the next message loads the chat model, about half a minute)
#   scripts/gpu.sh status   is it off, what is loaded, how much GPU memory is used
#
# How: "off" creates the file gpu-off on the model volume. The server's readiness probe (deploy/ollama/deployment.yaml) fails while
# that file exists, so the Service stops sending it requests and nothing can load a model again. "on" removes the file. Nothing is
# scaled, deleted or suspended, so there is no drift for Flux to undo, and the state survives a pod restart.
# While off: chat, memory extraction and embeddings fail, and the Flux stage "inference" reports not ready.
# A reply that is being written when you run "off" finishes first (WAIT seconds at most).
# Servers: Ollama (namespace ollama) and llama.cpp (deploy/llamacpp, Deployment chat), whichever exist. For llama.cpp the file is
# ~/models/gpu-off on this PC, and its start script waits while the file exists. ~/.local/state/dsm-shai/gpu-off tells the watchdog
# (spec 27) that this is on purpose. Exit: 0 done, 1 not fully done (the text says what), 2 usage.
set -uo pipefail
KUBECTL=${KUBECTL:-kubectl}
WAIT=${WAIT:-180}      # longest wait for running replies to finish
SETTLE=${SETTLE:-20}   # must stay empty this long: a caller's open connection can outlive the Service endpoint
POLL=${POLL:-3}
SMI=${SMI:-$(command -v nvidia-smi || echo /usr/lib/wsl/lib/nvidia-smi)}

STATE=${STATUS_DIR:-$HOME/.local/state/dsm-shai}/gpu-off
MODELS=${MODELS_DIR:-$HOME/models}

# A server is namespace/deployment; its container has the deployment's name.
servers() { local s; for s in ollama/ollama llamacpp/chat; do [ -n "$($KUBECTL get deploy "${s#*/}" -n "${s%/*}" --ignore-not-found -o name 2>/dev/null)" ] && echo "$s"; done; }
in_pod() {
  local ns=${1%/*} name=${1#*/} p; shift
  p=$($KUBECTL -n "$ns" get pod -l "app.kubernetes.io/name=$name" --field-selector=status.phase=Running -o name 2>/dev/null | head -1)
  [ -n "$p" ] || { echo "$name: no running pod" >&2; return 1; }
  timeout 60 $KUBECTL -n "$ns" exec "$p" -c "$name" -- "$@"
}
gated() { $KUBECTL -n "${1%/*}" get deploy "${1#*/}" -o jsonpath='{.spec.template.spec.containers[0].readinessProbe.exec.command}' 2>/dev/null | grep -q gpu-off; }
set_flag()   { case $1 in ollama/*) in_pod "$1" touch /root/.ollama/gpu-off;; *) touch "$MODELS/gpu-off";; esac; }
clear_flag() { case $1 in ollama/*) in_pod "$1" rm -f /root/.ollama/gpu-off;; *) rm -f "$MODELS/gpu-off";; esac; }
is_off()     { case $1 in ollama/*) in_pod "$1" sh -c 'test -e /root/.ollama/gpu-off && echo off || echo on';; *) [ -e "$MODELS/gpu-off" ] && echo off || echo on;; esac; }
# Names of the loaded models. Fails (not "empty") when the server cannot be asked.
loaded() {
  local out
  case $1 in
    ollama/*) out=$(in_pod "$1" ollama ps) || return 1; echo "$out" | awk 'NR>1 {print $1}';;
    *) in_pod "$1" sh -c 'pidof llama-server >/dev/null && echo llama-server || true';;
  esac
}
unload() {
  case $1 in
    ollama/*) in_pod "$1" ollama stop "$2" >/dev/null 2>&1;;
    *) in_pod "$1" sh -c 'kill $(pidof llama-server)' >/dev/null 2>&1;;      # the container starts again and waits for "on"
  esac
}
gpu_line() { "$SMI" --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader 2>/dev/null | sed 's/^/gpu: /' || true; }

list=$(servers)
[ -n "$list" ] || { echo "no model server found (is the cluster up?)" >&2; exit 1; }
rc=0
case ${1:-} in
  off)
    mkdir -p "$(dirname "$STATE")" && touch "$STATE"
    for s in $list; do
      gated "$s" || { echo "$s: its readiness probe does not know gpu-off, so a request would load a model again; is this version deployed?" >&2; rc=1; }
      set_flag "$s" || { echo "$s: could not set the off flag" >&2; rc=1; }
    done
    for s in $list; do
      start=$SECONDS; empty_since=
      while :; do
        if ! names=$(loaded "$s"); then echo "$s: cannot read what is loaded" >&2; rc=1; break; fi
        if [ -z "$names" ]; then
          empty_since=${empty_since:-$SECONDS}
          [ $((SECONDS - empty_since)) -ge "$SETTLE" ] && { echo "$s: nothing loaded"; break; }
        else
          empty_since=
          for m in $names; do unload "$s" "$m"; done
          if [ $((SECONDS - start)) -ge "$WAIT" ]; then echo "$s: still loaded after ${WAIT}s: $(echo $names) (a reply is still being written; run this again, or restart the server)" >&2; rc=1; break; fi
        fi
        sleep "$POLL"
      done
    done
    gpu_line
    [ $rc = 0 ] && echo "GPU off. Turn it back on with: scripts/gpu.sh on" ;;
  on)
    for s in $list; do clear_flag "$s" || { echo "$s: could not clear the off flag" >&2; rc=1; }; done
    [ $rc = 0 ] && rm -f "$STATE" && echo "GPU on. Models load on the next request." ;;
  status)
    for s in $list; do
      state=$(is_off "$s") || { echo "$s: cannot tell"; rc=1; continue; }
      if names=$(loaded "$s"); then echo "$s: $state; loaded: $(echo ${names:-nothing})"; else echo "$s: $state; loaded: unknown"; rc=1; fi
      gated "$s" || echo "$s: readiness probe does not know gpu-off; \"off\" would only unload once"
    done
    gpu_line ;;
  *) sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
exit $rc
