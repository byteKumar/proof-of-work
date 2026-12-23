#!/usr/bin/env bash
# Optional: the whole docs folder, for the full scan (scan.py --all). One request for the
# repository archive at the same commit (about 500 MB, mostly media); only pages/docs is kept.
set -euo pipefail
COMMIT="${COMMIT:-607ee2d6958b40801cb41809dab153637c46f686}"
cd "$(dirname "$0")"
mkdir -p website
curl -fsSL "https://codeload.github.com/inngest/website/tar.gz/$COMMIT" \
  | tar -xz -C website --strip-components=1 --wildcards "*/pages/docs/*" "*/redirects.mjs"
echo "docs pages: $(find website/pages/docs -name '*.mdx' | wc -l)"
