#!/usr/bin/env bash
# Download a storage.to file via its raw link.
# Usage: download.sh <file_id> [output_path]
# Note: datacenter IPs may get Cloudflare 403 on /r/ — then use a browser.
set -euo pipefail
ID="${1:?usage: download.sh <file_id> [output_path]}"
OUT="${2:-}"
if [ -n "$OUT" ]; then
  curl -L --fail -o "$OUT" "https://storage.to/r/$ID"
else
  curl -LO --fail "https://storage.to/r/$ID"
fi
