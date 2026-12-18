#!/usr/bin/env bash
# Tạo nhãn và 10 issue đầu tiên lên repo GitHub hiện tại.
# Cần GitHub CLI: https://cli.github.com/ (chạy `gh auth login` trước).
set -euo pipefail

command -v gh >/dev/null || { echo "Cần cài GitHub CLI (gh) và chạy 'gh auth login'." >&2; exit 1; }

cd "$(dirname "$0")/../issues"

for l in data spec core tools watch legal huawei; do
  gh label create "$l" --force >/dev/null
done

for f in [0-9][0-9]-*.md; do
  title=$(head -n1 "$f" | sed 's/^# //')
  labels=$(grep -m1 '^labels:' "$f" | sed 's/^labels: *//')
  body=$(mktemp)
  tail -n +2 "$f" | grep -v '^labels:' > "$body"
  echo "Tạo issue: $title"
  gh issue create --title "$title" --body-file "$body" --label "$labels"
  rm -f "$body"
done
