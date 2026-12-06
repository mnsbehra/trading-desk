#!/bin/sh
# Blocks a commit if staged changes contain any word listed in private/patterns.txt
# (one word or regex per line). That file is git-ignored, so the list itself stays private.
# Install once:  cp check_private.sh .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
LIST="private/patterns.txt"
if [ ! -f "$LIST" ]; then
  echo "Warning: $LIST not found - no privacy check done."; exit 0
fi
PATTERNS=$(grep -v '^\s*$' "$LIST" | paste -sd'|' -)
if git diff --cached -U0 | grep -E '^\+' | grep -Eiq "$PATTERNS"; then
  echo "Commit blocked: staged changes contain personal details:"
  git diff --cached -U0 | grep -E '^\+' | grep -Ein "$PATTERNS"
  exit 1
fi
exit 0
