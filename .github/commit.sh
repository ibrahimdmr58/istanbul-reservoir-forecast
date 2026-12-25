#!/usr/bin/env bash
# Commit the given paths if the first one changed, and tell the next job whether it did.
# (demo/data.js holds the time of the run, so it would always count as a change.)
set -euo pipefail
message=$1
shift
git add -- "$@"
if git diff --cached --quiet -- "$1"; then
  echo "changed=false" >> "$GITHUB_OUTPUT"
  exit 0
fi
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit --quiet -m "$message"
git pull --quiet --rebase
git push --quiet
echo "changed=true" >> "$GITHUB_OUTPUT"
