#!/usr/bin/env bash
# Downloads the six docs pages this fix touches, at the commit the patch was made against.
# Plain GETs to raw.githubusercontent.com, one per second. Nothing is sent to inngest.com.
set -euo pipefail
COMMIT="${COMMIT:-607ee2d6958b40801cb41809dab153637c46f686}"
cd "$(dirname "$0")"
mkdir -p website
while read -r path; do
  [ -z "$path" ] && continue
  mkdir -p "website/$(dirname "$path")"
  curl -fsSL "https://raw.githubusercontent.com/inngest/website/$COMMIT/$path" -o "website/$path"
  echo "saved $path"
  sleep 1
done < pages.txt
