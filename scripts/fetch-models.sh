#!/usr/bin/env bash
# Download the llama.cpp model files (spec 25) to ~/models, pinned to a revision and checked by SHA-256. Run once on a new PC; a file
# that is already there and correct is kept. deploy/llamacpp mounts the folder read-only; nothing is downloaded at run time.
# Usage: scripts/fetch-models.sh [qwen38] [embed] [qwen4]     (default: the first two, 11 GB; qwen4 is the 32 GB loser of the spec 25 trial)
set -euo pipefail
dir=${MODELS_DIR:-$HOME/models}
hf=https://huggingface.co
get() { # folder, file name, sha256, url
  local f="$dir/$1/$2"
  mkdir -p "$dir/$1"
  if [ -f "$f" ] && echo "$3  $f" | sha256sum -c --quiet 2>/dev/null; then echo "ok       $f"; return; fi
  echo "fetching $f"
  curl -fL --retry 5 -C - -o "$f.part" "$4"
  echo "$3  $f.part" | sha256sum -c --quiet || { echo "checksum mismatch: $f.part" >&2; exit 1; }
  mv "$f.part" "$f"
}
q4=$hf/unsloth/Qwen4-35B-A3B-GGUF/resolve/e1bd2361e113c6445bcacb4f1f9c8b99e46a2dda/UD-IQ4_XS
for what in "${@:-qwen38 embed}"; do for m in $what; do case $m in
  qwen4)
    get qwen4-35b-a3b Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf 9ac1d6d207656af457571f7acd06896f0af1a71c40cd14ea1c99d2c1d2bd1832 "$q4/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
    get qwen4-35b-a3b Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf 419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4 "$q4/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf" ;;
  qwen38) get qwen3.8-27b Qwen3.8-27B-UD-IQ3_XXS.gguf c0b7c3038681ed2e3040456c1dd45f9858b6c2290bed172c70388a94874f3eee \
    "$hf/unsloth/Qwen3.8-27B-GGUF/resolve/4af51b3542f775b0a8e4b310bfb3f17e01c306c9/Qwen3.8-27B-UD-IQ3_XXS.gguf" ;;
  embed) get nomic-embed-text-v1.5 nomic-embed-text-v1.5.f16.gguf 970aa74c0a90ef7482477cf803618e776e173c007bf957f635f1015bfcfef0e6 \
    "https://registry.ollama.ai/v2/library/nomic-embed-text/blobs/sha256:970aa74c0a90ef7482477cf803618e776e173c007bf957f635f1015bfcfef0e6" ;;
  *) echo "unknown model: $m" >&2; exit 2 ;;
esac; done; done
