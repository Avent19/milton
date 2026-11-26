#!/usr/bin/env bash
# Saves The bot's progress into the repository. Runs after every update.
set -euo pipefail
git config user.name "tradebot"
git config user.email "tradebot@users.noreply.github.com"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git add -A data
if git diff --cached --quiet; then
  echo "Nothing new to save."
  exit 0
fi
git commit -q -m "Bot update $(date -u +'%Y-%m-%d %H:%M UTC')"
for i in 1 2 3 4; do
  if git pull --rebase --autostash -q origin "$BRANCH" && git push -q origin "HEAD:$BRANCH"; then
    echo "Saved."
    exit 0
  fi
  echo "Push failed (attempt $i), retrying..."
  sleep $((i * 5))
done
echo "Could not save The bot's progress. Check the repository."
exit 1
