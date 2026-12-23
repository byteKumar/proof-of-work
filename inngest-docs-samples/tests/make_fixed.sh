#!/usr/bin/env bash
# Copies the downloaded pages and applies fix.patch to the copy.
# Uses patch(1), not git apply: git apply inside another git checkout skips these paths.
set -euo pipefail
cd "$(dirname "$0")/../check"
rm -rf website-fixed && cp -r website website-fixed
patch -d website-fixed -p1 --forward --quiet < ../fix.patch
changed=$( (diff -rq website website-fixed || true) | wc -l)
[ "$changed" -gt 0 ] || { echo "fix.patch changed nothing" >&2; exit 1; }
echo "fix.patch applied to check/website-fixed ($changed files changed)"
