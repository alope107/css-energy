#!/bin/bash
# experiments/sleep/sweep.sh : the sleep knobs (SLEEP_K, SLEEP_DX, SLEEP_DA: src/gen3d.py) against settling and what
# the sleep froze (rewake.js), on 32-body scenes and scenes.json's 8-body stress scenes. Builds into out/sleep/, prints
# one rewake.js JSON line per page, tagged with its variant. Run from css-physics/.
# VARS="name:K:DX:DA …", BIG (32-body scenes), SMALL (scenes.json's), CAP (physics ms) override.
set -eo pipefail
OUT=out/sleep; mkdir -p $OUT
VARS=${VARS:-"before:45:0.03:0.0008 x4:45:0.12:0.0032 a16:45:0.03:0.0128 default:45:0.12:0.0128"}
BIG=${BIG:-"rain tower"}
SMALL=${SMALL:-"flip r1 r7"}
CAP=${CAP:-20000}
for v in $VARS; do IFS=: read name k dx da <<<"$v"
  for s in $BIG; do SLEEP_K=$k SLEEP_DX=$dx SLEEP_DA=$da SCENE=$s SCENE_LIST=$s COUNTS=32 PLAIN=1 \
    python3 src/build3d.py $OUT/$name-$s.html >/dev/null; done
  for s in $SMALL; do SLEEP_K=$k SLEEP_DX=$dx SLEEP_DA=$da BODIES_JSON=experiments/sleep/scenes.json \
    SCENE=$s SCENE_LIST=$s COUNTS=8 PLAIN=1 python3 src/build3d.py $OUT/$name-$s.html >/dev/null; done
done
for s in $BIG $SMALL; do for v in $VARS; do name=${v%%:*}
  node experiments/sleep/rewake.js $OUT/$name-$s.html $CAP | sed "s/^{/{\"variant\":\"$name\",\"scene\":\"$s\",/"
done; done
