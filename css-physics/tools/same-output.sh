#!/bin/bash
# same-output.sh DIR: run the 3D generators (gen3d.py and css-fps's gen.py, which share src/rigid3d.py) over a spread of configurations and
# write each output to DIR/<config>.json. Run once before a refactor and once after into another DIR, then
# `diff -r A B`: identical files mean the refactor changed nothing the pages get (the configurations exercise the
# knobs' branches: counts, PFX/minify, scenes, box counts, widgets bodies, boolean gates, sharing, inlining, patches).
set -e
out=$(realpath -m "$1"); mkdir -p "$out"
cd "$(dirname "$0")/../.."
G=css-physics/src/gen3d.py
run() { name=$1; shift; env "$@" python3 $G "$out/$name.json" 2>/dev/null; }
for n in 8 16 24 32 48 64; do run "n$n" NBOX=$((n / 2)) NSPH=$((n / 2)) & done; wait
for n in 8 16 64; do run "pfx$n" NBOX=$((n / 2)) NSPH=$((n / 2)) PFX=E & done; wait
run field64 NBOX=32 NSPH=32 SCENE=field FIELD_GAP=30 TRAY=2 &
run box4 NBOX=4 NSPH=12 &
run widgets BODIES_JSON=css-physics/experiments/widgets/bodies.json NBOX=4 NSPH=4 &
run boolq NBOX=8 NSPH=8 BOOLQ=1 FFQ=0 HYPOT1=0 &
wait
run noshare NBOX=8 NSPH=8 SHARE=0 INLINE2=0 &
run inl NBOX=8 NSPH=8 NOINLINE=0 INL_ONLY1=0 INL_DEPTH=3 &
run patch NBOX=8 NSPH=8 PATCHW=even PATCHB=soft PSEUDOROT=0 ROLLB=0.02 &
run patch2 NBOX=8 NSPH=8 PATCHW=depth OWNLEV=1 OWNSET=013 SIMPLIFY=0 RATE=120 &
wait
python3 css-fps/src/gen.py "$out/fps.json" 2>/dev/null
ls "$out" | wc -l
