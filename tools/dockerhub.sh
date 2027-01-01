#!/usr/bin/env bash
# Build from a committed snapshot so local settings never enter the release.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
case "${1:-}" in
  --check)
    [[ $# == 1 ]]
    ref=HEAD
    version=dev
    ;;
  --publish)
    [[ $# == 2 && $2 =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 2
    version=$2
    ref="refs/tags/$version"
    local_sha=$(git rev-parse --verify "$ref")
    remote_sha=$(git ls-remote --exit-code origin "$ref" | cut -f1)
    [[ "$local_sha" == "$remote_sha" ]] || { echo "Tag differs from origin" >&2; exit 1; }
    ;;
  *) echo "Usage: $0 --check | --publish vX.Y.Z" >&2; exit 2 ;;
esac

work=$(mktemp -d)
image="sickprodigy/enshrouded-server:check-$$"
trap 'rm -rf "$work"; docker image rm "$image" >/dev/null 2>&1 || true' EXIT
git archive "$ref" | tar -x -C "$work"
cd "$work"
DATA_DIR=/tmp/world docker compose config -q
docker buildx build --builder server-isolated --platform linux/amd64 --load \
  --build-arg VERSION="$version" -t "$image" .
bash tests/image.sh "$image"
if [[ $1 == --publish ]]; then
  for tag in "$version" latest; do
    target="docker.io/sickprodigy/enshrouded-server:$tag"
    docker tag "$image" "$target"
    docker push "$target"
  done
fi
