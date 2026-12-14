#!/bin/sh
# impostor.sh name...: render each Lod prop's 8-direction impostor atlas into textures/props/imp_<name>.webp
set -e
cd "$(dirname "$0")/../.."
for n in "$@"; do
  set -- $(python3 experiments/visuals/impostor.py "$n" out/vis/imp_$n.html)
  node experiments/visuals/atlas.js out/vis/imp_$n.html out/vis/imp_$n.png "$2" "$3"
  python3 -c "from PIL import Image; Image.open('out/vis/imp_$n.png').save('textures/props/imp_$n.webp', quality=90, method=6)"
  ls -la textures/props/imp_$n.webp
done
