#!/usr/bin/env bash
# Create a storage.to collection. Usage: collection.sh [expected_file_count]
set -euo pipefail
COUNT="${1:-0}"
BODY="{}"
if [ "$COUNT" != "0" ]; then BODY="{\"expected_file_count\":$COUNT}"; fi
curl -s -X POST "https://storage.to/api/collection" \
  -H "Content-Type: application/json" -d "$BODY"
echo
