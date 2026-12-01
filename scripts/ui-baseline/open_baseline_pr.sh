#!/usr/bin/env bash
set -euo pipefail

if git diff --cached --quiet; then exit 0; fi
git commit -m "$1" \
  -m "Source: $SOURCE_SHA" -m "Review: $GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
branch="automation/ui-baselines-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
git push origin HEAD:"refs/heads/$branch"
pr=$(gh pr create --repo "$BASELINE_REPO" --base main --head "$branch" --title "$1" \
  --body "Reviewed source: $SOURCE_SHA. [Capture and review]($GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID).")
echo "Baseline publication PR: $pr" >> "$GITHUB_STEP_SUMMARY"
gh pr merge "$pr" --repo "$BASELINE_REPO" --merge --match-head-commit "$(git rev-parse HEAD)"
pin=$(gh pr view "$pr" --repo "$BASELINE_REPO" --json mergeCommit --jq '.mergeCommit.oid')
[[ "$pin" =~ ^[a-f0-9]{40}$ ]]
echo "Approved baseline revision: $pin" >> "$GITHUB_STEP_SUMMARY"
