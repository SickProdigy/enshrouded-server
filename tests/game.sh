#!/usr/bin/env bash
# Explicit online acceptance test. The source mount is always read-only.
set -euo pipefail
source_dir=${1:?Pass an absolute path to a staged server directory containing world0.ksd under savegame}
image=${2:-sickprodigy/enshrouded-server:dev}
[[ $source_dir == /* && $source_dir != / ]] || exit 2
volume=$(docker volume create)
cid=
# shellcheck disable=SC2317
cleanup() {
  if [[ -n "$cid" ]]; then
    docker stop -t 120 "$cid" >/dev/null || true
    docker rm "$cid" >/dev/null || true
  fi
  docker volume rm "$volume" >/dev/null
}
trap cleanup EXIT

# Only copy the binaries, manifest and world. Never copy passwords or the Wine prefix.
docker run --rm --network none --entrypoint bash \
  --mount "type=bind,src=$source_dir,dst=/source,readonly" -v "$volume:/data" \
  "$image" -ec '
    cd /source
    test -s savegame/world0.ksd
    mkdir -p /data/server/{savegame,steamapps}
    cp *.exe *.dll *.dat *.kfc* steam_appid.txt /data/server/
    cp steamapps/*.acf /data/server/steamapps/
    cp savegame/world0.ksd /data/server/savegame/
    python3 -c "import secrets; print(secrets.token_hex(12))" > /data/admin
    chmod 600 /data/admin
    chown -R 1000:1000 /data
  '
cid=$(docker run -d --cpus=2 --memory=4g --stop-timeout=120 \
  -v "$volume:/opt/enshrouded" -e ADMIN_PASSWORD_FILE=/opt/enshrouded/admin \
  -e SERVER_QUERYPORT=25639 -e SERVER_NAME=RuntimeTest -e UPDATE_ENABLED=false "$image")
for _ in {1..90}; do
  [[ $(docker inspect -f '{{.State.Running}}' "$cid") == true ]] || exit 1
  if [[ $(docker inspect -f '{{.State.Health.Status}}' "$cid") == healthy ]] &&
      docker logs "$cid" 2>&1 | grep -F 'Savegame deserialization took' >/dev/null; then
    docker exec "$cid" python3 -c 'import manager as m; assert m.a2s.info(m.address()).password_protected'
    docker exec "$cid" python3 manager.py backup
    docker stop -t 120 "$cid" >/dev/null
    test "$(docker inspect -f '{{.State.ExitCode}}' "$cid")" = 0
    docker logs "$cid" 2>&1 | grep -F 'Trigger gameflow shutdown' >/dev/null
    echo 'Verified Steam query, save loading, backup and shutdown'
    exit 0
  fi
  sleep 3
done
echo 'Timed out waiting for game readiness' >&2
exit 1
