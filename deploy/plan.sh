#!/usr/bin/env bash
# plan.sh: the projects a run of the deploy workflow builds, one per line (its plan job runs this; deploy-check tests it).
#   a push to main     every project whose site may differ from production's: whose inputs (deploy/inputs) changed since the last push whose
#                      run succeeded. Not since the push before this one: its run may have failed, or been cancelled while it waited
#   a push to preview… every project the branch changed since leaving main
#   by hand            the ones named, or all
# From the workflow: EVENT, REF, INPUT_PROJECTS, GITHUB_REPOSITORY, and GH_TOKEN (reads earlier runs' results). It holds no secret, and the
# deploy job, which does, takes nothing from here but names it knows.
set -euo pipefail
cd "$(dirname "$0")/.."
all=$(awk '!/^#/ && NF && $1 != "all" { print $1 }' deploy/inputs)

if [ "$EVENT" = workflow_dispatch ]; then
  [ "$INPUT_PROJECTS" != all ] || INPUT_PROJECTS=$all
  for p in $INPUT_PROJECTS; do
    grep -qx -e "$p" <<<"$all" || { echo "::error::unknown project '$p' (one of: $(echo $all))" >&2; exit 1; }
    echo "$p"
  done
  exit
fi

# the commits to compare with; "none" (no such run, no history in common) is no commit, so everything is deployed
if [ "$REF" = refs/heads/main ]; then
  # that last push's, and those of the runs after it: each may have deployed some projects before it failed, or been started by hand for some
  bases=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/deploy.yml/runs?branch=main&per_page=100" --jq '
    [.workflow_runs[] | select(.status == "completed")] | sort_by(.run_started_at) | reverse
    | (map(.event == "push" and .conclusion == "success") | index(true)) as $last
    | if $last == null then "none" else .[:$last + 1][].head_sha end') || bases=none
else
  bases=$(git merge-base origin/main HEAD) || bases=none
fi
echo "changes since: $(echo $bases)" >&2
for p in $all; do
  mapfile -t paths < <(awk -v p="$p" '$1 == p || $1 == "all" { for (i = 2; i <= NF; i++) print $i }' deploy/inputs)
  for base in $bases; do
    # (git fails for "none", and for a commit a force push dropped)
    if ! git diff --quiet "$base" HEAD -- "${paths[@]}" 2>/dev/null; then echo "$p"; break; fi
  done
done
