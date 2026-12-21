#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
cd "$(dirname "$0")/.."
stage=$(mktemp -d /tmp/pockeyback.XXXXXX)
python3 scripts/costco.py --output "$stage/verified"
if [[ -d "$stage/verified" ]]; then
  echo "Verified snapshots staged in $stage/verified. Local fallback does not push."
else
  rmdir "$stage"
fi
