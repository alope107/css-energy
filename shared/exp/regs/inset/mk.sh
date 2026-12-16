#!/bin/bash
# mk.sh — regenerate every page the report used (pages/: correctness and precision; t/: timing). ~15 MB, not kept.
set -e; cd "$(dirname "$0")"; mkdir -p pages t; G="python3 gen.py"
V24=16777216; V25=33554432
for s in "inset 1000000 px lit" "top 1000000 px lit" "inset $V24 px lit" "top $V24 px lit" "inset $V25 px lit" \
         "inset 1000000 pct lit" "inset $V24 pct lit" "inset 1000000 px var" "top 1000000 px var" "inset $V24 px var"; do
  set -- $s; python3 prec.py pages/prec-$1-$2-$3-$4.html $1 $2 $3 $4 >/dev/null; done
for R in 8 32 64 128 512 2048; do $G pages/c-inset-$R.html form=inset R=$R; done
for R in 64 512 2048; do $G pages/c-top-$R.html form=top R=$R; done
$G pages/c-inset-2048-K16.html form=inset R=2048 K=16; $G pages/c-inset-2048-K64.html form=inset R=2048 K=64
T="lk=0 frac=0"
$G t/none.html form=none $T; $G t/none-clkinset.html form=none $T clk=inset
for R in 128 512 1024; do for m in count const; do
  $G t/top-$R-$m.html form=top R=$R mode=$m $T; $G t/inK1-$R-$m.html form=inset R=$R K=1 mode=$m $T; done; done
cp t/top-512-const.html t/top-512-const-AA.html
for m in count const static; do $G t/inK16-512-$m.html form=inset R=512 K=16 mode=$m $T; done
$G t/inK256-512-count.html form=inset R=512 K=256 mode=count $T
$G t/top-512-static.html form=top R=512 mode=static $T; $G t/inK1-512-static.html form=inset R=512 mode=static $T
$G t/top-512-static-noanim.html form=top R=512 mode=static anim=0 $T
$G t/top-512-const-noanim.html form=top R=512 mode=const anim=0 $T; $G t/inK1-512-const-noanim.html form=inset R=512 mode=const anim=0 $T
for c in 16 128; do $G t/top-512-mix$c.html form=top R=512 mode=mix chg=$c $T; $G t/inK1-512-mix$c.html form=inset R=512 mode=mix chg=$c $T; done
for K in 16 64; do $G t/inK$K-1024-const.html form=inset R=1024 K=$K mode=const $T; done
$G t/inK1-1024-const-ts0.html form=inset R=1024 mode=const ts=0 $T; $G t/top-1024-const-ts0.html form=top R=1024 mode=const ts=0 $T
$G t/inK1-128-count-clkinset.html form=inset R=128 mode=count $T clk=inset
$G t/top-512-const-sat.html form=top R=512 mode=const sat=60 $T; $G t/inK1-512-const-sat.html form=inset R=512 mode=const sat=60 $T
$G t/inK1-512-const-sat-clkinset.html form=inset R=512 mode=const sat=60 clk=inset $T
