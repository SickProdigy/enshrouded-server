#!/usr/bin/env bash
set -euo pipefail
image=${1:?pass the local image tag}
here=$(cd "$(dirname "$0")" && pwd)
run() { docker run --rm --network none "$@"; }
run --entrypoint wine "$image" --version | grep '^wine-11'
run --entrypoint sh "$image" -ec 'command -v steamcmd; command -v wineserver'
docker run --rm -i --network none --entrypoint python3 "$image" - < "$here/test_runtime.py"
# Verify that the real entrypoint fails for the intended reason before Steam runs.
if output=$(run -e UPDATE_ENABLED=false "$image" 2>&1); then
  echo "Missing world accepted" >&2; exit 1
fi
grep -q 'Missing or empty world0.ksd' <<<"$output" || { echo "$output"; exit 1; }
if output=$(run -e REQUIRE_WORLD=false -e ADMIN_PASSWORD=fixture -e UPDATE_ENABLED=false "$image" 2>&1); then
  exit 1
fi
grep -q 'Server absent' <<<"$output" || { echo "$output"; exit 1; }
