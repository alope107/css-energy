#!/bin/bash
# openframe.sh BASE: shotframe.js on BASE's lab (twice: the noise) and this tree's, whole and with parts of the opening off
set -e; cd "$(dirname "$0")/.."; D=$(mktemp -d); (cd .. && git archive "$1") | tar -x -C "$D"
(cd "$D/css-fps" && PLAIN=1 python3 src/build.py out/cascade.html >/dev/null); PLAIN=1 python3 src/build.py out/cascade.html >/dev/null
cp "$D/css-fps/out/cascade.html" out/_of.html; rm -rf "$D"; C=out/cascade.html
node experiments/shotframe.js out/_of.html out/_of.html $C "$C+.fill{display:none!important}" "$C+.fill,.fill i{animation:none!important}" "$C+.pt>.rip{display:none!important}" "$C+.pt{--nq:0!important}"
rm out/_of.html
