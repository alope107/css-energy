#!/bin/bash
# experiments/sleep/sweep.sh : css-fps's sleep knobs (css-physics/src/rigid3d.py sleep_params) against settling and what
# the sleep froze (drop.js: every body dropped, then re-woken at rest), over seeds and encodings. Builds into
# out/sleep/, prints one drop.js JSON line per run, tagged. Run from css-fps/. VARS="name:K:DX:DA …", ENCS, SEEDS.
set -eo pipefail
OUT=out/sleep; mkdir -p $OUT
VARS=${VARS:-"base:45:0.03:0.0008 x2:45:0.06:0.0016 x4:45:0.12:0.0032 a16:45:0.03:0.0128 x4a16:45:0.12:0.0128"}
ENCS=${ENCS:-"quat mrp"}
SEEDS=${SEEDS:-"1 2 3 4"}
for v in $VARS; do IFS=: read name k dx da <<<"$v"; for o in $ENCS; do
  SLEEP_K=$k SLEEP_DX=$dx SLEEP_DA=$da ORIENT=$o PLAIN=1 python3 src/build.py $OUT/$name-$o.html >/dev/null 2>&1
done; done
for s in $SEEDS; do for o in $ENCS; do for v in $VARS; do name=${v%%:*}
  node experiments/sleep/drop.js $OUT/$name-$o.html $s 20 | sed "s/^{/{\"variant\":\"$name\",\"enc\":\"$o\",\"scene\":\"seed$s\",/"
done; done; done
