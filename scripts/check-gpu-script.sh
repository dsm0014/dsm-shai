#!/bin/bash
# Offline test of scripts/gpu.sh with a stand-in kubectl: off sets the flags and stops the server, a server that stays is reported, on
# clears the flags, and a server without the readiness gate is called out. Also checks that the gate is in the manifest.
cd "$(dirname "$0")/.." || exit 2
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
cat > "$t/kubectl" <<'K'
#!/bin/bash
S=$(dirname "$0"); a="$*"
case "$a" in
  *"get pod -l"*) [ -e "$S/nopod" ] || echo pod/x;;
  *"get deploy"*jsonpath*) [ -e "$S/nogate" ] || echo '["/bin/sh","-c","test ! -e gpu-off"]';;
  *"kill "*) [ -e "$S/stuck" ] || rm -f "$S/model";;
  *pidof*) [ -e "$S/model" ] && echo running || echo stopped;;
  *) echo "unexpected: $a" >&2; exit 9;;
esac
K
printf '#!/bin/sh\necho "1 MiB, 2 MiB, 0 %%"\n' > "$t/smi"; chmod +x "$t/kubectl" "$t/smi"
export STATUS_DIR="$t/state" MODELS_DIR="$t/models"; mkdir "$t/models"
export KUBECTL="$t/kubectl" SMI="$t/smi" WAIT=1 POLL=0.2
bad=0
t() { # name, wanted exit, wanted text, command
  local out rc; out=$(bash scripts/gpu.sh "$4" 2>&1); rc=$?
  if [ "$rc" = "$2" ] && grep -q -- "$3" <<<"$out"; then echo "ok   $1"; else echo "FAIL $1 (exit $rc): $out"; bad=1; fi
}
touch "$t/model"
t "status shows the running server" 0 "on; server: running" status
t "off stops it" 0 "GPU off" off
[ -e "$t/models/gpu-off" ] && [ -e "$t/state/gpu-off" ] && [ ! -e "$t/model" ] || { echo "FAIL off left the server or set no flag"; bad=1; }
t "status shows off" 0 "off; server: stopped" status
t "on clears the flags" 0 "GPU on" on
[ ! -e "$t/models/gpu-off" ] && [ ! -e "$t/state/gpu-off" ] || { echo "FAIL a flag stayed"; bad=1; }
touch "$t/model" "$t/stuck"; t "a server that stays is an error" 1 "still runs" off; rm -f "$t/stuck" "$t/model"
touch "$t/nogate"; t "a missing readiness gate is an error" 1 "does not know gpu-off" off; rm -f "$t/nogate"
touch "$t/nopod"; t "no pod is an error" 1 "cannot be asked" off; rm -f "$t/nopod"
t "no argument prints the usage" 2 "gpu.sh off" ""
grep -q "test ! -e .*gpu-off" deploy/llamacpp/chat.yaml || { echo "FAIL deploy/llamacpp/chat.yaml has no gpu-off readiness gate"; bad=1; }
exit $bad
