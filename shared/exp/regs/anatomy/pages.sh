#!/bin/bash
# pages.sh — regenerate every microbenchmark page REPORT.md cites (pages/*.html) and the in-situ css-physics builds (real/).
# REAL=1 also builds real/ (css-physics PLAIN debug builds, 3-10 MB each).
set -e; cd "$(dirname "$0")"; mkdir -p pages real
G(){ n=$1; shift; python3 gen.py pages/$n.html "$@"; }
B="N=512 READERS=16"
# A: decomposition (base = css-physics-like layout, readers split 16 ways)
G a_base $B; cp pages/a_base.html pages/a_base2.html; G a_chg0 $B CHG=0; G a_rb0 $B RB=0; G a_out $B WHERE=out; G a_wb0 $B WB=0; G a_none $B WHERE=none
# B: registrations, subjects per element, scrollers
G b_e1k $B EXTRA=1000; G b_e4k $B EXTRA=4000; G b_e4kn $B EXTRA=4000 EXTRAINH=0; G b_ax1 $B AX=1; G b_persc1 $B PERSC=1; G b_wbinh0 $B WBINH=0
# C: timeline-scope layout, keyframes, range, precomputed <length>
G c_ts0 $B TS=0; G c_ts24 $B TS=24; G c_ts8 $B TS=8; G c_ts128 $B TS=128; G c_kf4 $B KF=4; G c_range $B "RANGE=cover 0% cover 100%"; G c_topvar $B TOPVAR=1
# D: containment, sizes, inherited set size
G d_subcs $B SUBCONTAIN=strict; G d_sccs $B SCCONTAIN=strict; G d_scsize $B SCSIZE=100000; G d_regsabs $B REGSPOS=absolute; G d_vis $B VIS=visible
G d_lp96 $B LP=96; G d_lp96n0 $B LP=96 N=0; G d_lp8 $B LP=8; G d_lp8n0 $B LP=8 N=0
# E: one reader element (today) vs split; the quadratic post-paint term
G e_n0 N=0; for n in 64 128 256 392 512; do G e_n${n}_r1 N=$n; done; for r in 2 4 8 32; do G e_n512_r$r N=512 READERS=$r; done
G e_n512_r1_chg0 N=512 CHG=0; G e_n512_r1_chgk8 N=512 CHGK=8; G e_n512_r16_chgk8 N=512 CHGK=8 READERS=16
# F: subject declaration form
G f_simple $B SIMPLE=1; G f_inline $B INLINE=1; G f_both $B SIMPLE=1 INLINE=1; G f_bothcs $B SIMPLE=1 INLINE=1 SUBCONTAIN=strict SCCONTAIN=strict
# G: reader levels x non-inherited registrations
G g_r64 N=512 READERS=64; G g_r1_e4kn N=512 EXTRA=4000 EXTRAINH=0; G g_r16_e4kn $B EXTRA=4000 EXTRAINH=0; G g_r64_e4kn N=512 READERS=64 EXTRA=4000 EXTRAINH=0
# J: js-minus-js-like (392 registers, one scroller each, 1 axis, 1/16 change per pass)
G j_cur N=392 AX=1 PERSC=1 CHGK=16; cp pages/j_cur.html pages/j_cur2.html; G j_rd8 N=392 AX=1 PERSC=1 READERS=8 CHGK=16
G j_ax2 N=392 CHGK=16; G j_best N=392 READERS=8 CHGK=16; G j_none N=392 WHERE=none; G j_curall N=392 AX=1 PERSC=1; G j_bestall N=392 READERS=8
# H: proposals (today vs drop-in) at css-physics 32 bodies, 32 bodies + 768 slots, js-minus-js
G h_none N=0; G h424_now N=424; G h424_prop N=424 READERS=8 SIMPLE=1; G h1192_now N=1192 CHGK=4; G h1192_prop N=1192 READERS=24 SIMPLE=1 CHGK=4
G h392_now N=392 AX=1 PERSC=1 CHGK=16; G h392_prop N=392 READERS=8 SIMPLE=1 CHGK=16
if [ -n "$REAL" ]; then
  (cd ../../../../css-physics && COUNTS=16 PLAIN=1 python3 src/build3d.py ../shared/exp/regs/anatomy/real/p16.html && COUNTS=32 PLAIN=1 python3 src/build3d.py ../shared/exp/regs/anatomy/real/p32.html)
  cp real/p16.html real/p16b.html
  for k in 4 8 16; do python3 split_readers.py real/p16.html real/p16_rd$k.html $k; done
  for k in 4 6 8 16; do python3 split_readers.py real/p32.html real/p32_rd$k.html $k; done
  python3 inject.py real/p16.html real/p16_z256.html 256; python3 inject.py real/p16.html real/p16_z256c0.html 256 0
  python3 split_readers.py real/p16_z256.html real/p16_z256_rd16.html 16
fi
