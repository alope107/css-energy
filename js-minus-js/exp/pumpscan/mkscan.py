#!/usr/bin/env python3
"""mkscan.py D HOLD LATCH START out.html: the editor scan clocked by layout passes instead of frames.

- A pass counter --n: a view-timeline register (subject at offset n + 1), +1 every useful style+layout pass.
- The pump (../../../survey PRIMITIVES.md finding 1): D nested contain-intrinsic-size: auto elements whose widths
  follow n, so Chrome runs D + 2 useful passes a frame. content-visibility: visible, not auto (auto contains anchors).
- FizzBuzz's rows in the probe font (readback/mkfont2.py), font-variation-settings "SCAN" column + 1: every pass
  reshapes the rows at the next column; each row ends with a sentinel span (anchor --s<k>) as wide as the code - 31.
- The column: HOLD passes each. START 0: sweep forever from load (column n / HOLD mod 64). START > 0: one sweep,
  columns 0..63 from pass START, then parked at 64 (no lookups, no cell hit).
- LATCH 1: a latch cell per (row, column): a remembered-size leaf (contain-intrinsic-size: auto), content-visibility
  visible and as wide as its row's sentinel (anchor-size) while its column is read, hidden otherwise, holding the
  width. The cells sit outside the nest but deeper than it (a chain of D + 2 display: contents wrappers): leaves record
  every pass only when deeper than the nest (finding 2), and inside the nest each pass re-laid out all of them.
  Restyles are confined: --n and --col don't inherit (explicit inherit where read), and a column group's hit flag --gh
  is the only inherited value its cells see, so a pass restyles the cells of the two groups whose flag changed.
"""
import os, sys
D, HOLD, LATCH, START, OUT = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, '..', '..', 'tests', 'suite', 'fizzbuzz.js')).read().rstrip('\n').split('\n')
NESTCV = os.environ.get("NESTCV", "auto")   # auto: each level contained (cheap); visible was needed only while cells sat inside the nest
esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
R, H = len(src), 100000
col = (f'mod(round(down, var(--n) / {HOLD}), 64)' if START == 0
       else f'clamp(-1, round(down, (var(--n) - {START}) / {HOLD}), 64)')
css = f"""
@font-face {{ font-family: P; src: url(probe64.woff2); font-display: block; }}
@property --n {{ syntax: '<integer>'; inherits: false; initial-value: 0; }}
@property --col {{ syntax: '<integer>'; inherits: false; initial-value: 0; }}
@property --gh {{ syntax: '<integer>'; inherits: true; initial-value: 0; }}
@keyframes kn {{ from {{ --n: {H}; }} to {{ --n: -1; }} }}
#top {{ timeline-scope: --tn; animation: kn auto linear both; animation-timeline: --tn; --col: {col}; }}
.sc {{ position: absolute; left: 0; top: 0; width: 1px; height: {H}px; overflow: hidden; visibility: hidden; --n: inherit; }}
.sub {{ position: absolute; left: 0; width: 1px; height: 1px; view-timeline: --tn block; --n: inherit; top: calc(mod(var(--n) + 1, 50000) * 1px); }}
.cis {{ content-visibility: {NESTCV}; contain-intrinsic-size: auto 10px; --n: inherit; width: calc(10px + mod(var(--n) + var(--k), 100) * 1px); min-height: 10px; }}
#ed {{ position: absolute; top: 40px; left: 0; font: 16px/24px P; white-space: pre; --col: inherit; font-variation-settings: "SCAN" calc(var(--col) + 1); }}
#ed > div {{ height: 24px; }}
.dc {{ display: contents; --col: inherit; }} #cells {{ --col: inherit; }}
.g {{ --col: inherit; --gh: calc(1 - min(1, abs(var(--col) - var(--j)))); }}
.c {{ position: absolute; height: 1px; contain-intrinsic-size: auto 0px auto 1px; overflow: hidden;
  content-visibility: if(style(--gh: 1): visible; else: hidden);
  width: if(style(--gh: 1): anchor-size(var(--a) width, 0px); else: auto); }}
"""
nest = ''.join(f'<div class="cis" style="--k: {d}">' for d in range(D)) + '<b>x</b>' + '</div>' * D
rows = ''.join(f'<div><span>{esc(src[k])}</span><span class="s" style="anchor-name: --s{k}">⁘</span></div>' for k in range(R))
cells = ''
if LATCH:
    groups = ''.join(f'<div class="g" style="--j: {j}">' + ''.join(
        f'<div class="c" data-k="{k}" data-j="{j}" style="--a: --s{k}; top: {300 + k * 2}px; left: {j}px"></div>' for k in range(R)) + '</div>' for j in range(64))
    cells = '<div class="dc">' * (D + 2) + f'<div id="cells">{groups}</div>' + '</div>' * (D + 2)
end = START + 64 * HOLD if START else 0
open(OUT, 'w').write(f'<!doctype html><meta charset="utf-8"><style>{css}</style><div id="top" data-start="{START}" data-end="{end}">'
                     f'<div class="sc"><div class="sub"></div></div><div id="ed">{rows}</div>{nest}{cells}</div>')
