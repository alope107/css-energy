#!/bin/bash
# experiments/sleep/sweep.sh : the sleep knobs (SLEEP_K, SLEEP_DX, SLEEP_DA; rigid3d.sleep_params) against
# settling and what the sleep froze (rewake.js), on 32-body scenes and orient's 8-body stress scenes, quat and mrp.
# Builds into out/sleep/, prints one rewake.js JSON line per page, tagged with its variant. Run from css-physics/.
# VARS="name:K:DX:DA …", ENCS, BIG (32-body scenes), SMALL (scenes.json's), CAP (physics ms) override.
set -eo pipefail
OUT=out/sleep; mkdir -p $OUT
VARS=${VARS:-"base:45:0.03:0.0008 x2:45:0.06:0.0016 x4:45:0.12:0.0032 a16:45:0.03:0.0128 x4a16:45:0.12:0.0128"}
ENCS=${ENCS:-"quat mrp"}
BIG=${BIG:-"rain tower"}
SMALL=${SMALL:-"flip r1 r7"}
CAP=${CAP:-20000}
for v in $VARS; do IFS=: read name k dx da <<<"$v"
  for o in $ENCS; do
    for s in $BIG; do SLEEP_K=$k SLEEP_DX=$dx SLEEP_DA=$da ORIENT=$o SCENE=$s SCENE_LIST=$s COUNTS=32 PLAIN=1 \
      python3 src/build3d.py $OUT/$name-$o-$s.html >/dev/null 2>&1; done
    for s in $SMALL; do SLEEP_K=$k SLEEP_DX=$dx SLEEP_DA=$da ORIENT=$o BODIES_JSON=experiments/orient/scenes.json \
      SCENE=$s SCENE_LIST=$s COUNTS=8 PLAIN=1 python3 src/build3d.py $OUT/$name-$o-$s.html >/dev/null 2>&1; done
  done
done
for s in $BIG $SMALL; do for o in $ENCS; do for v in $VARS; do name=${v%%:*}
  node experiments/sleep/rewake.js $OUT/$name-$o-$s.html $CAP | sed "s/^{/{\"variant\":\"$name\",\"enc\":\"$o\",\"scene\":\"$s\",/"
done; done; done
