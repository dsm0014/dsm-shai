#!/bin/bash
# Offline test of scripts/gpu.sh with a stand-in kubectl: off sets the flag and unloads, a model that never unloads is reported,
# on clears the flag, and a server without the readiness gate is called out. Also checks that the gate is in the Ollama manifest.
cd "$(dirname "$0")/.." || exit 2
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
cat > "$t/kubectl" <<'K'
#!/bin/bash
S=$(dirname "$0"); a="$*"
case "$a" in
  "get deploy ollama"*) echo deployment.apps/ollama;;
  "get deploy chat"*) [ -e "$S/llama" ] && echo deployment.apps/chat;;
  *"get pod -l"*) [ -e "$S/nopod" ] || echo pod/x;;
  *"get deploy"*jsonpath*) [ -e "$S/nogate" ] || echo '["/bin/sh","-c","test ! -e gpu-off"]';;
  *"-n ollama"*"-- touch "*) touch "$S/flag";;
  *"-n ollama"*"-- rm -f "*) rm -f "$S/flag";;
  *"ollama ps"*) [ -e "$S/broken" ] && exit 1; echo "NAME ID"; [ -e "$S/model" ] && echo "chat:1 abc"; true;;
  *"ollama stop"*) [ -e "$S/stuck" ] || rm -f "$S/model";;
  *"-n ollama"*"test -e"*) [ -e "$S/flag" ] && echo off || echo on;;
  *pidof*kill*|*"kill "*) rm -f "$S/lmodel";;
  *pidof*) [ -e "$S/lmodel" ] && echo llama-server; true;;
  *) echo "unexpected: $a" >&2; exit 9;;
esac
K
printf '#!/bin/sh\necho "1 MiB, 2 MiB, 0 %%"\n' > "$t/smi"; chmod +x "$t/kubectl" "$t/smi"
export STATUS_DIR="$t/state" MODELS_DIR="$t/models"; mkdir "$t/models"
export KUBECTL="$t/kubectl" SMI="$t/smi" WAIT=2 SETTLE=1 POLL=0.2
bad=0
t() { # name, wanted exit, wanted text, command
  local out rc; out=$(bash scripts/gpu.sh "$4" 2>&1); rc=$?
  if [ "$rc" = "$2" ] && grep -q -- "$3" <<<"$out"; then echo "ok   $1"; else echo "FAIL $1 (exit $rc): $out"; bad=1; fi
}
touch "$t/model"
t "status shows the loaded model" 0 "ollama/ollama: on; loaded: chat:1" status
t "off unloads" 0 "GPU off" off
[ -e "$t/flag" ] && [ ! -e "$t/model" ] || { echo "FAIL off left the model or set no flag"; bad=1; }
t "status shows off" 0 "ollama/ollama: off; loaded: nothing" status
t "on clears the flag" 0 "GPU on" on
[ ! -e "$t/flag" ] || { echo "FAIL flag still there"; bad=1; }
touch "$t/model" "$t/stuck"; t "a model that stays loaded is an error" 1 "still loaded" off; rm -f "$t/stuck" "$t/model"
touch "$t/broken"; t "an unreadable server is not called empty" 1 "cannot read" off; rm -f "$t/broken"
touch "$t/nogate"; t "a missing readiness gate is an error" 1 "does not know gpu-off" off; rm -f "$t/nogate"
touch "$t/nopod"; t "no pod is an error" 1 "could not set" off; rm -f "$t/nopod"
touch "$t/llama" "$t/lmodel"; t "llama.cpp is stopped too" 0 "llamacpp/chat: nothing loaded" off
[ -e "$t/models/gpu-off" ] && [ -e "$t/state/gpu-off" ] || { echo "FAIL no flag for llama.cpp or the watchdog"; bad=1; }
t "on gives both back" 0 "GPU on" on
[ ! -e "$t/models/gpu-off" ] && [ ! -e "$t/state/gpu-off" ] || { echo "FAIL a flag stayed"; bad=1; }
t "no argument prints the usage" 2 "gpu.sh off" ""
for f in deploy/ollama/deployment.yaml deploy/llamacpp/chat.yaml; do
  [ ! -e "$f" ] || grep -q "test ! -e .*gpu-off" "$f" || { echo "FAIL $f has no gpu-off readiness gate"; bad=1; }
done
exit $bad
