#!/bin/bash
set -euo pipefail
base=https://niukun000.github.io/receiptscanner-flyer-data
matches() {
  for region in ON WEST ATL QC; do
    file="flyer-$region-current.json"
    curl -fsS --max-time 20 "$base/$file?revision=$(git rev-parse HEAD)" | cmp -s - "$file" || return 1
  done
}
if matches; then
  echo 'All four live feeds match the checkout.'
  exit 0
fi
# Push events made with GITHUB_TOKEN do not trigger the legacy Pages build.
gh api --method POST "repos/$GITHUB_REPOSITORY/pages/builds"
for attempt in {1..15}; do
  sleep 15
  if matches; then exit 0; fi
done
echo '::error::Published feeds differ from main. Check GitHub Pages builds.'
exit 1
