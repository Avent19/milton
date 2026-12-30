#!/usr/bin/env bash
# Saves The bot's progress into the repository. Runs after every update.
# If another run changed the same file in the meantime (a conflict), nothing on main is touched and no conflict marks are
# left in the data files: this run's data goes to its own branch, rescue/bot-<run number>, so it can be merged by hand.
set -euo pipefail
git config user.name "tradebot"
git config user.email "tradebot@users.noreply.github.com"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git add -A data
if git diff --cached --quiet; then
  if [ "$(git rev-list --count "origin/$BRANCH..HEAD" 2>/dev/null || echo 1)" = "0" ]; then
    echo "Nothing new to save."
    exit 0
  fi
  echo "Sending an earlier save that did not get through."
else
  git commit -q -m "Bot update $(date -u +'%Y-%m-%d %H:%M UTC')"
fi
for i in 1 2 3 4; do
  if git pull --rebase --autostash -q origin "$BRANCH" && git push -q origin "HEAD:$BRANCH"; then
    echo "Saved."
    exit 0
  fi
  if [ -d "$(git rev-parse --git-path rebase-merge)" ] || [ -d "$(git rev-parse --git-path rebase-apply)" ]; then
    git rebase --abort
    RESCUE="rescue/bot-${GITHUB_RUN_ID:-$(date -u +%Y%m%d%H%M%S)}"
    if git push -q --force origin "HEAD:refs/heads/$RESCUE"; then
      echo "Another run changed the same data. This run's data is safe on the branch $RESCUE."
    else
      echo "Another run changed the same data, and the rescue branch could not be sent either."
    fi
    exit 1
  fi
  echo "Push failed (attempt $i), retrying..."
  sleep $((i * ${SAVE_WAIT:-5}))
done
echo "Could not save The bot's progress. Check the repository."
exit 1
