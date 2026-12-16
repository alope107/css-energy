#!/bin/bash
# experiments/orient/compare.sh: every orientation encoding (ORIENT=quat|euler|rotvec|mrp) built side by side for a look
# by hand, with an index: css-physics/out/compare/index.html. Run from css-physics/ (~3 min).
#   css-physics  the published page per encoding (16 bodies; it links 8–32), and the stress scenes at 8 bodies
#                (scenes.json: flip, yaw180, yaw90, the random drop r1)
#   css-fps      the lab per encoding, and the lab with its boxes upside down (css-fps/experiments/orient/flipped.css)
# NAME=x builds into out/x/ instead (both projects). The sleep knobs pass through (rigid3d.sleep_params,
# experiments/sleep/README.md), FPS_ENV="SLEEP_DX=…" overrides them for css-fps, and the index says which were set:
#   SLEEP_DX=0.12 SLEEP_DA=0.0128 FPS_ENV="SLEEP_DX=0.03" NAME=compare-sleep bash experiments/orient/compare.sh
set -eo pipefail
cd "$(dirname "$0")/../.."
NAME=${NAME:-compare}
OUT=out/$NAME FPS=../css-fps
mkdir -p $OUT $FPS/out/$NAME
ENCS="quat euler rotvec mrp"
SCN="flip yaw180 yaw90 r1"
for o in $ENCS; do
  ORIENT=$o python3 src/build3d.py $OUT/$o.html 2>&1 | tail -1
  for s in $SCN; do
    BODIES_JSON=experiments/orient/scenes.json SCENE=$s SCENE_LIST=$s COUNTS=8 PLAIN=1 ORIENT=$o \
      python3 src/build3d.py $OUT/$o-$s.html 2>&1 | tail -1
  done
  (cd $FPS && env $FPS_ENV ORIENT=$o python3 src/build.py out/$NAME/$o-lab.html 2>&1 | tail -1 &&
   env $FPS_ENV ORIENT=$o LEVEL=experiments/orient/flipped.css python3 src/build.py out/$NAME/$o-flipped.html 2>&1 | tail -1)
done

DESC_quat='the quaternion’s x, y, z; w = √(1 − x² − y² − z²) (main)'
DESC_euler='Euler angles, R = Rz(c)·Ry(b)·Rx(a)'
DESC_rotvec='rotation vector: angle × axis'
DESC_mrp='modified Rodrigues parameters: tan(angle/4) × axis (no trig)'
{
  cat <<'EOF'
<!DOCTYPE html><meta charset="utf-8"><title>Orientation encodings, side by side</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:64em;margin:2em auto;padding:0 1em;color:#222}
table{border-collapse:collapse;margin:1em 0}td,th{border:1px solid #ccc;padding:.35em .7em;text-align:left;vertical-align:top}
th{background:#f4f4f4}code{font-size:90%}small{color:#666}</style>
<h1>Orientation encodings, side by side</h1>
<p>Each column is one encoding of a body's orientation in its 3 registers. The solver turns it into a quaternion only
where it's used, under that use's gate, so a sleeping body costs the same in every encoding. Things to look for: boxes
that keep shivering or creeping instead of going to sleep (most likely in <b>quat</b>, for boxes resting upside down),
and anything that snaps or spins wrongly.</p>
EOF
  SL=$(env | grep -E '^SLEEP_(K|DX|DA)=' | sort | tr '\n' ' ')
  echo "<p><b>Sleep:</b> ${SL:-the defaults (SLEEP_K=45 SLEEP_DX=0.03 SLEEP_DA=0.0008)}${FPS_ENV:+; css-fps: $FPS_ENV}</p>"
  echo '<table><tr><th></th>'
  for o in $ENCS; do v=DESC_$o; echo "<th>$o<br><small>${!v}</small></th>"; done
  echo '</tr><tr><th>css-physics<br><small>16 bodies; the page links 8–32</small></th>'
  for o in $ENCS; do echo "<td><a href=\"$o.html\">page</a></td>"; done
  echo '</tr>'
  for s in $SCN; do
    case $s in
      flip) d='4 boxes stacked upside down';; yaw180) d='4 boxes stacked, yawed ~180°';;
      yaw90) d='4 boxes stacked, yawed ~90° (Euler’s gimbal lock)';; r1) d='random drop (quat once failed to sleep)';;
    esac
    echo "<tr><th>$s<br><small>$d; 8 bodies</small></th>"
    for o in $ENCS; do echo "<td><a href=\"$o-$s.html\">$s</a></td>"; done
    echo '</tr>'
  done
  echo '<tr><th>css-fps<br><small>the lab</small></th>'
  for o in $ENCS; do echo "<td><a href=\"../../../css-fps/out/$NAME/$o-lab.html\">lab</a></td>"; done
  echo '</tr><tr><th>css-fps<br><small>the lab, boxes upside down</small></th>'
  for o in $ENCS; do echo "<td><a href=\"../../../css-fps/out/$NAME/$o-flipped.html\">flipped</a></td>"; done
  echo '</tr></table>'
  echo '<p><small>Built by css-physics/experiments/orient/compare.sh; results in experiments/orient/REPORT.md.</small></p>'
} > $OUT/index.html
echo "$OUT/index.html"
