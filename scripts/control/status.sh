#!/usr/bin/env bash
# /status (spec 26): health, queue and model in use, in a few lines. Read-only. Every part has its own short time limit, so one dead
# component cannot hide the others; a part that does not answer says "unknown".
set -uo pipefail
k() { timeout 6 kubectl --request-timeout=5s "$@" 2>/dev/null; }

if pods="$(k get pods -A --no-headers)" && [ -n "$pods" ]; then
  bad="$(awk '$4!="Running" && $4!="Completed" && $4!="Succeeded" && $4!="Error" {print "  "$1"/"$2": "$4}
              $4=="Running" {split($3,r,"/"); if (r[1]!=r[2]) print "  "$1"/"$2": not ready"}' <<<"$pods" | head -8)"
  echo "Pods: $([ -n "$bad" ] && printf 'PROBLEM\n%s' "$bad" || echo ok)"
else
  echo "Pods: unknown (the cluster does not answer)"
fi

if flux="$(k -n flux-system get kustomizations.kustomize.toolkit.fluxcd.io --no-headers \
    -o custom-columns='N:.metadata.name,R:.status.conditions[?(@.type=="Ready")].status')" && [ -n "$flux" ]; then
  late="$(awk '$2!="True" {printf "%s ", $1}' <<<"$flux")"
  echo "Updates from git: ${late:+not applied: }${late:-ok}"
else
  echo "Updates from git: unknown"
fi

# /props does not wake a model that sleeps.
case "$(k -n llamacpp exec deploy/chat -- curl -sf -m 4 http://127.0.0.1:8080/props | grep -o '"is_sleeping":[a-z]*')" in
  *false) echo "Chat model: in GPU memory" ;;
  *true)  echo "Chat model: unloaded, the next message loads it" ;;
  *)      echo "Chat model: unknown, it does not answer$([ -e "$HOME/.local/state/dsm-shai/gpu-off" ] && echo " (the GPU was freed with /gpu off)")" ;;
esac

PATH="$PATH:/usr/lib/wsl/lib"
gpu="$(timeout 5 nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits 2>/dev/null | head -1)"
[ -n "$gpu" ] && awk -F', *' '{printf "GPU: %s%% busy, %.1f of %.1f GB used\n", $1, $2/1024, $3/1024}' <<<"$gpu" || echo "GPU: unknown"

# Counts only, never text: one line for delegated tasks, one for the owner's own chat.
queue() {
  k -n hermes exec -i "deploy/$1" -c hermes -- python3 -I - <<'PY'
import os, sqlite3
db = sqlite3.connect("file:/opt/data/state.db?mode=ro", uri=True, timeout=3)
rows = dict(db.execute("SELECT status, count(*) FROM session_admissions WHERE status != 'terminal' GROUP BY 1"))
running = rows.pop("started", 0)
print("%d running, %d waiting%s" % (running, sum(rows.values()), ", PAUSED" if os.path.exists("/opt/data/ESTOP") else ""))
PY
}
tasks="$(queue hermes-tasks)"; echo "Delegated tasks: ${tasks:-unknown}"
chat="$(queue hermes-next)"; echo "Hermes chat: ${chat:-unknown}"
