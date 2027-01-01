#!/usr/bin/env bash
# /undo (spec 26): open a pull request that reverts the last change the cluster applied. It NEVER merges: the owner does, on GitHub.
# GitHub makes the revert itself (gh pr revert), so no checkout, branch or push happens here. Asking twice gives the same pull request.
set -uo pipefail
REPO="${UNDO_REPO:-dsm0014/dsm-shai}"
say() { echo "$*"; }

sha="$(timeout 8 kubectl --request-timeout=6s -n flux-system get gitrepository flux-system -o jsonpath='{.status.artifact.revision}' 2>/dev/null)"
sha="${sha##*:}"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { say "The cluster does not say which change it applied last. Nothing was done."; exit 1; }

pr="$(timeout 15 gh api "repos/$REPO/commits/$sha/pulls" -q '[.[] | select(.merged_at != null)][0].number // empty' 2>/dev/null)"
[[ "$pr" =~ ^[0-9]+$ ]] || { say "The last applied commit (${sha:0:7}) did not come from a pull request, so it needs a manual revert. Nothing was done."; exit 1; }

title="Revert #$pr (asked with /undo)"
open="$(timeout 15 gh pr list -R "$REPO" --state open --limit 100 --json title,url -q ".[] | select(.title == \"$title\") | .url" 2>/dev/null | head -1)"
[ -z "$open" ] || { say "Already open: $open"; say "Nothing changes until you merge it."; exit 0; }

url="$(timeout 30 gh pr revert "$pr" -R "$REPO" --title "$title" \
  --body "Reverts #$pr, the last change the cluster had applied (${sha:0:7}). Opened by the /undo command. It is not merged automatically." 2>&1 | grep -oE 'https://github.com/[^ ]+/pull/[0-9]+' | tail -1)"
[ -n "$url" ] || { say "GitHub did not create the revert of #$pr (a later change may conflict with it). Nothing was done."; exit 1; }
say "Revert of #$pr is open: $url"
say "Nothing changes until you merge it."
