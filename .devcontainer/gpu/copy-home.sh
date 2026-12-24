#!/bin/bash
# copy-home.sh: on the machine docker runs on, once, from the repo's folder there: copies the default container's downloads
# (~/src, ~/android, …) into the volumes that the GPU container mounts at the same places. The default container is
# only read, running or stopped; a volume that already holds something is left alone.
#   bash .devcontainer/gpu/copy-home.sh [folder …]        (default: every folder with a volume)
set -eo pipefail
D=${DOCKER:-docker} ROOT=$(cd "$(dirname "$0")/../.." && pwd)
[ $# -gt 0 ] || set -- src android chrome-for-testing pw166 webkits
old=$($D ps -aq --filter "label=devcontainer.local_folder=$ROOT" --filter "label=devcontainer.config_file=$ROOT/.devcontainer/devcontainer.json" | head -n 1)
[ -n "$old" ] || { echo "copy-home.sh: no default dev container of $ROOT on this machine (docker ps -a)"; exit 1; }
image=$($D inspect -f '{{.Image}}' "$old")
for d; do
  if [ -n "$($D run --rm -v "css-energy-$d:/v/$d" --entrypoint ls "$image" -A "/v/$d")" ]; then echo "$d: the volume css-energy-$d already has files, left alone"; continue; fi
  echo "$d: copying…"
  # (docker cp writes a tar of the folder itself, so unpacking it beside the mount gives the volume its owner too)
  $D cp "$old:/home/pwuser/$d" - | $D run --rm -i -u root -v "css-energy-$d:/v/$d" --entrypoint tar "$image" x -p --numeric-owner -C /v
  echo "$d: done"
done
