#!/usr/bin/env bash
set -euo pipefail
image=${1:?pass the local image tag}
run() { docker run --rm --network none "$@"; }
if run "$image" true; then echo "Missing world accepted" >&2; exit 1; fi
if run -e REQUIRE_WORLD=typo "$image" true; then exit 1; fi
# shellcheck disable=SC2016
run -e REQUIRE_WORLD=false "$image" sh -ec '
  test -x /usr/local/etc/enshrouded/bootstrap
  test "$BACKUP_MAX_COUNT" = 3
  test "$UPDATE_CHECK_PLAYERS" = true
  python3 -c "import a2s"
  command -v steam-health
'
# shellcheck disable=SC2016
run --entrypoint sh "$image" -ec '
  mkdir -p /opt/enshrouded/server/savegame
  file=/opt/enshrouded/server/savegame/world0.ksd
  touch "$file"
  if world-check true; then exit 1; fi
  echo fixture > "$file"
  world-check echo ready | grep -qx ready
'
