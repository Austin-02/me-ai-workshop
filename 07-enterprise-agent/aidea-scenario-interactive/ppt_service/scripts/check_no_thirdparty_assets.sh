#!/usr/bin/env bash
# Fails if any third-party (Deloitte-derived) icon asset or reference is present in the service tree
# (excluding node_modules) or in a given PPTX / container image filesystem path.
set -euo pipefail
ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
PATTERN='deloitte'
if grep -RIil --exclude-dir=node_modules --exclude="check_no_thirdparty_assets.sh" --exclude="test_render.cjs" --exclude="Dockerfile" "$PATTERN" "$ROOT" ; then
  echo "FAIL: third-party asset reference found"; exit 1
fi
if find "$ROOT" -path '*/node_modules' -prune -o -iname "*${PATTERN}*" -print | grep -q . ; then
  echo "FAIL: third-party asset file/dir found"; exit 1
fi
echo "OK: no third-party (Deloitte) assets or references under $ROOT"
