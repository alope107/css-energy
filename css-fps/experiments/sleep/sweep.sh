#!/bin/bash
# experiments/sleep/sweep.sh : css-fps's sleep knobs (src/gen.py SLEEP_K, SLEEP_DX, SLEEP_DA) against settling and what
# the sleep froze (drop.js: every body dropped, then re-woken at rest), over seeds. Builds into out/sleep/, prints one
# drop.js JSON line per run, tagged. Run from css-fps/. VARS="name:K:DX:DA …", SEEDS override.
set -eo pipefail
OUT=out/sleep; mkdir -p $OUT
VARS=${VARS:-"before:45:0.03:0.0008 default:45:0.03:0.0128 x4a16:45:0.12:0.0128"}
SEEDS=${SEEDS:-"1 2 3 4"}
for v in $VARS; do IFS=: read name k dx da <<<"$v"
  SLEEP_K=$k SLEEP_DX=$dx SLEEP_DA=$da PLAIN=1 python3 src/build.py $OUT/$name.html >/dev/null
done
for s in $SEEDS; do for v in $VARS; do name=${v%%:*}
  node experiments/sleep/drop.js $OUT/$name.html $s 20 | sed "s/^{/{\"variant\":\"$name\",\"scene\":\"seed$s\",/"
done; done
