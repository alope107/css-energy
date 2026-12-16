#!/usr/bin/env python3
"""prec.py OUT.html FORM V UNIT WRITE [K] — a static precision page, one register per test value v.
FORM: inset (K subjects at top 0, height 0, registers in their view-timeline lists, inset = ±v px)
      top (today's css-physics form: a 1x1 subject per 2 registers, top/left = V - v/V*(V+1) px).
V: scroller size, px. UNIT: px, or pct (inset written as v/V*100 %).
WRITE: lit (the inset/top is a literal calc: the timeline path alone), var (it reads var(--n<i>), --n<i> a
       calc-computed registered number = v: the path a real register takes, var() included).
The readback keyframes are offset by O = floor(v) (from {--x: V-O} to {--x: -O}), so --x<i> is v - O, small, and its
6-significant-digit serialization shows the error. Values: VALUES below (those > V skipped).
"""
import sys, random, math
out, form, V, unit, write = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5]
K = int(sys.argv[6]) if len(sys.argv) > 6 else 1
random.seed(7)
VALUES = [0, 1 / 64, 1 / 32, 3 / 64, 1 / 16, 0.3, 1, 2.5, 1000.5, 4095.75, 65535.25, 131071.125, 262143.984375,
          262144.015625, 300000.3, 500000.123, 524287.5, 999999, 999999.984375, 1e6, 1048575.75, 2 ** 22 + 0.5,
          2 ** 23 - 1, 2 ** 23 + 1.25, 2 ** 24 - 3.5, 2 ** 24, 2 ** 25 - 1]
VALUES += [round(random.uniform(0, 1e6), 6) for _ in range(20)]
VALUES += [round(random.uniform(1e6, 2 ** 24), 6) for _ in range(10)]
VALUES = [v for v in VALUES if v <= V]
R = len(VALUES)
f = lambda x: repr(float(x)) if x != int(x) else str(int(x))
O = [math.floor(v) for v in VALUES]
css = [f'@property --{p}{i} {{ syntax: "<number>"; inherits: true; initial-value: 0; }}' for i in range(R) for p in 'nx']
css.append('.ts { timeline-scope: ' + ', '.join(f'--t{i}' for i in range(R)) + '; }')
if form == 'inset':
    css += [f'@keyframes q{i} {{ from {{ --x{i}: {f(V - O[i])}; }} to {{ --x{i}: {f(-O[i])}; }} }}' for i in range(R)]
else:
    css += [f'@keyframes q{i} {{ from {{ --x{i}: {f(-O[i])}; }} to {{ --x{i}: {f(V - O[i])}; }} }}' for i in range(R)]
css.append('#LS { animation: ' + ', '.join(f'q{i} linear both' for i in range(R)) + '; animation-timeline: ' +
           ', '.join(f'--t{i}' for i in range(R)) + '; }')
# calc-computed (not literal) so var() serializes it as a computed number
css.append('#L0 { ' + ' '.join(f'--n{i}: calc({f(v)});' for i, v in enumerate(VALUES)) + ' }')
css.append(f'.sc {{ position: relative; height: {f(V)}px; width: {f(V)}px; overflow: hidden; }}')
css.append('.wrap { height: 20px; width: 20px; overflow: hidden; }')
src = (lambda i: f(VALUES[i])) if write == 'lit' else (lambda i: f'var(--n{i})')
html = []
if form == 'inset':
    def ins(i):
        if unit == 'pct':
            return f'calc(-1% * {src(i)} * {100 / V!r}) calc(1% * {src(i)} * {100 / V!r})'
        return f'calc(-1px * {src(i)}) calc(1px * {src(i)})'
    groups = [list(range(R))[k::K] for k in range(K)]
    for k, g in enumerate(groups):
        css.append(f'#s{k} {{ position: absolute; top: 0; left: 0; height: 0; width: 1px; view-timeline: ' +
                   ', '.join(f'--t{i} block' for i in g) + '; view-timeline-inset: ' + ', '.join(ins(i) for i in g) + '; }')
        html.append(f'<i id="s{k}"></i>')
else:
    pos = lambda i: f'calc(({f(V)} - {src(i)} / {f(V)} * {f(V + 1)}) * 1px)'
    for k in range(0, R, 2):
        if k + 1 < R:
            css.append(f'#s{k} {{ position: absolute; width: 1px; height: 1px; view-timeline: --t{k} block, --t{k+1} inline; top: {pos(k)}; left: {pos(k+1)}; }}')
        else:
            css.append(f'#s{k} {{ position: absolute; width: 1px; height: 1px; view-timeline: --t{k} block; top: {pos(k)}; }}')
        html.append(f'<i id="s{k}"></i>')
page = ('<!DOCTYPE html>\n<html><head><style>\n' + '\n'.join(css) + '\n</style></head><body>\n'
        '<div class="ts"><div id="LS"><div id="L0"><div class="wrap"><div class="sc">' + ''.join(html) +
        '</div></div></div></div></div>\n<script type="application/json" id="vals">' +
        repr([[float(v), o] for v, o in zip(VALUES, O)]) + '</script></body></html>\n')
open(out, 'w').write(page)
print(out, R, 'registers')
