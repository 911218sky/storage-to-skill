#!/usr/bin/env bash
# Upload several files into ONE storage.to collection, concurrently.
# Usage: upload.sh <file1> [file2 ...]
# Env: WORKERS (default 16; use 32 for >1GB files)
set -euo pipefail
cd "$(dirname "$0")/.."
WORKERS="${WORKERS:-16}"

COLL_JSON="$(./scripts/collection.sh "$#")"
COLL_ID="$(printf '%s' "$COLL_JSON" | python3 -c 'import sys,json; print(json.load(sys.stdin)["collection"]["id"])')"
COLL_URL="$(printf '%s' "$COLL_JSON" | python3 -c 'import sys,json; print(json.load(sys.stdin)["collection"]["url"])')"
echo "collection: $COLL_URL"

pids=()
for f in "$@"; do
  python3 scripts/upload.py "$f" "$(basename "$f")" "$COLL_ID" "$WORKERS" &
  pids+=($!)
done
fail=0
for p in "${pids[@]}"; do wait "$p" || fail=1; done
echo "collection link: $COLL_URL"
exit "$fail"
