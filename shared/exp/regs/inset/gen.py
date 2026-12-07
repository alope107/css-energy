#!/usr/bin/env python3
"""gen.py OUT.html key=value … — a register microbenchmark page.

  form=inset|top|top1|none  inset: registers in the view-timeline lists of K fixed subjects (top 0, height 0), written
                            through view-timeline-inset; top: today's css-physics form, a 1x1 subject per 2 registers
                            (top/left); top1: one register per subject (top only); none: no registers (the chain alone)
  R=128                     registers
  K=1                       subjects for form=inset (registers dealt round-robin)
  mode=count|const|static|mix  mix: every chg-th register (chg=16) counts, the rest settle; count: every register changes every pass (n = max(x, o) + s); const: the subjects are
                            restyled every pass (inside the restyled chain) but their values settle; static: literal
                            values on subjects outside the chain (animations on timelines only, no subject restyle)
  D=8 W=16                  solver-like chain: D nested levels of W registered numbers, each a function of the level
                            above and a clock register (--clk, its own top-form subject) that advances every pass
  V=1000000                 scroller size, px
  anim=1                    0: no readback animations (--x<i> constant on #LS), for the cost split
  clk=top                   inset: the clock register written through view-timeline-inset too
  frac=1                    0: integer strides only
  lk=1                      1: the pass counts --k<i> on #LK (0 for timing pages: R declarations a pass)
  ts=24                     timeline names per nested timeline-scope wrapper (0: one list on the outermost wrapper)
  sat=0                     >0: the clock saturates at that count (min(sat, clk + 1)), so the page can settle

Register i: offset o_i, stride s_i (OFFS/STRIDES below, values exact in float32), x_i read back on #LS into --x<i>, the
pass count k_i = (x_i - o_i)/s_i computed on #LK (all equal when every register advanced every pass). --clk's own
count is --kc. The page carries its parameters as JSON in #params.
"""
import sys, json
P = dict(form='inset', R='128', K='1', mode='count', D='8', W='16', V='1000000', ts='24', sat='0', lk='1')
for a in sys.argv[2:]:
    k, v = a.split('=', 1); P[k] = v
out = sys.argv[1]
form, R, K, mode, D, W, V, TS, SAT = P['form'], int(P['R']), int(P['K']), P['mode'], int(P['D']), int(P['W']), int(P['V']), int(P['ts']), int(P['sat'])
if form == 'none': R = 0
# strides and offsets chosen so every value keeps <= 6 significant digits for a few hundred passes (var() prints a
# registered number with 6: CSSNumericLiteralValue %.6g); frac=0 uses integer strides only (timing pages)
STRIDES = [1, 7, 0.25, 0.0625, 3, 13.5, 0.5, 2] if P.get('frac', '1') == '1' else [1, 7, 3, 2]
def stride(i): return STRIDES[i % len(STRIDES)]
def off(i):
    s = stride(i)
    if s == 0.0625: return i % 50
    if s in (0.25, 0.5): return (i * 37 % 90) * 100
    if s == 13.5: return (i * 37 % 90) * 1000
    return (i * 37 % 900) * 1000
fmt = lambda x: repr(float(x)) if x != int(x) else str(int(x))
css = []
# registered props: chain, registers, counts
props = [f'--a{d}_{j}' for d in range(D) for j in range(W)] + ['--clk', '--nclk', '--kc', '--xc']
props += [f'--{p}{i}' for i in range(R) for p in ('x', 'n', 'k')]
css += [f'@property {p} {{ syntax: "<number>"; inherits: true; initial-value: 0; }}' for p in props]
names = ['--tc'] + [f'--t{i}' for i in range(R)]
# timeline-scope wrappers
if TS > 0:
    chunks = [names[c:c + TS] for c in range(0, len(names), TS)]
else:
    chunks = [names]
for c, ch in enumerate(chunks):
    css.append(f'#ts{c} {{ timeline-scope: {", ".join(ch)}; }}')
# readback animations on #LS
CLK = P.get('clk', 'top')
if CLK == 'inset':
    css.append('@keyframes qc { from { --xc: %s; } to { --xc: 0; } }' % fmt(V))
else:
    css.append('@keyframes qc { from { --xc: 0; } to { --xc: %s; } }' % fmt(V))
for i in range(R):
    if form == 'inset':
        css.append(f'@keyframes q{i} {{ from {{ --x{i}: {V}; }} to {{ --x{i}: 0; }} }}')
    else:
        css.append(f'@keyframes q{i} {{ from {{ --x{i}: 0; }} to {{ --x{i}: {V}; }} }}')
anims = ['qc'] + [f'q{i}' for i in range(R)]
if P.get('anim', '1') == '1':
    css.append('#LS { animation: ' + ', '.join(f'{a} linear both' for a in anims) + '; animation-timeline: ' + ', '.join(names) + '; }')
else:   # anim=0: the clock alone is animated; register values are constants declared on #LS (no readback animations)
    css.append('#LS { animation: qc linear both; animation-timeline: --tc; ' + ' '.join(f'--x{i}: {fmt(off(i))};' for i in range(R)) + ' }')
# clock: --clk = xc read back; next = clk + 1 (or saturating)
nxt = f'min({SAT}, var(--xc) + 1)' if SAT > 0 else 'mod(var(--xc) + 1, 900000)'
css.append(f'#LT {{ --clk: var(--xc); --nclk: {nxt}; }}')
# chain
for d in range(D):
    decl = []
    for j in range(W):
        prev = f'var(--a{d-1}_{j})' if d else f'var(--clk)'
        nb = f'var(--a{d-1}_{(j+1) % W})' if d else '1'
        decl.append(f'--a{d}_{j}: calc({prev} * 0.5 + {nb} * 0.25 + var(--clk) * 0.125);')
    css.append(f'#L{d} {{ {" ".join(decl)} }}')
# writes at the last level
last = f'#L{D-1}' if D else '#LT'
if mode == 'count':
    css.append(f'{last}w {{ ' + ' '.join(f'--n{i}: calc(max(var(--x{i}), {fmt(off(i))}) + {fmt(stride(i))});' for i in range(R)) + ' }')
elif mode == 'mix':   # every chg-th register counts, the rest settle
    CH = int(P.get('chg', '16'))
    css.append(f'{last}w {{ ' + ' '.join((f'--n{i}: calc(max(var(--x{i}), {fmt(off(i))}) + {fmt(stride(i))});' if i % CH == 0 else
                                          f'--n{i}: max(var(--x{i}), {fmt(off(i))});') for i in range(R)) + ' }')
elif mode == 'const':
    css.append(f'{last}w {{ ' + ' '.join(f'--n{i}: max(var(--x{i}), {fmt(off(i))});' for i in range(R)) + ' }')
# counts (read by the harness)
ks = ' '.join(f'--k{i}: calc((var(--x{i}) - {fmt(off(i))}) / {fmt(stride(i))});' for i in range(R)) if P['lk'] == '1' else ''
css.append('#LK { --kc: var(--clk); ' + ks + ' }')
css.append(f'.sc {{ position: relative; height: {V}px; width: {V}px; overflow: hidden; }}')
css.append('.wrap { position: fixed; left: 0; top: 0; width: 0; height: 0; overflow: clip; visibility: hidden; }')
css.append('.sc > i { position: absolute; width: 1px; height: 1px; }')
if CLK == 'inset':
    css.append('#rc { top: 0; height: 0; view-timeline: --tc block; view-timeline-inset: calc(-1px * var(--nclk)) calc(1px * var(--nclk)); }')
else:
    css.append(f'#rc {{ view-timeline: --tc block; top: calc(({V} - var(--nclk) / {V} * {V+1}) * 1px); }}')

def val(i):  # what a subject writes for register i
    return f'{fmt(off(i))}' if mode == 'static' else f'var(--n{i})'

subj = []
if form == 'inset':
    groups = [list(range(R))[k::K] for k in range(K)]
    for k, g in enumerate(groups):
        if not g: continue
        css.append(f'#s{k} {{ top: 0; height: 0; view-timeline: ' + ', '.join(f'--t{i} block' for i in g) +
                   '; view-timeline-inset: ' + ', '.join(f'calc(-1px * {val(i)}) calc(1px * {val(i)})' for i in g) + '; }')
        subj.append(f'<i id="s{k}"></i>')
elif form in ('top', 'top1'):
    pos = lambda i: f'calc(({V} - {val(i)} / {V} * {V+1}) * 1px)'
    step = 2 if form == 'top' else 1
    for k in range(0, R, step):
        if step == 2 and k + 1 < R:
            css.append(f'#s{k} {{ view-timeline: --t{k} block, --t{k+1} inline; top: {pos(k)}; left: {pos(k+1)}; }}')
        else:
            css.append(f'#s{k} {{ view-timeline: --t{k} block; top: {pos(k)}; }}')
        subj.append(f'<i id="s{k}"></i>')
regs = '<div class="wrap"><div class="sc">' + ''.join(subj) + '</div></div>'
clock = '<div class="wrap"><div class="sc"><i id="rc"></i></div></div>'
# tree: ts wrappers > #LS > #LT > (clock regs) + #LK? > L0 > … > L{D-1} > #L{D-1}w > regs
inner = regs if mode != 'static' else ''
tree = f'<div id="L{D-1}w">{inner}</div>' if D else f'<div id="LTw">{inner}</div>'
for d in reversed(range(D)):
    tree = f'<div id="L{d}">{tree}</div>'
tree = f'<div id="LT">{clock}<div id="LK"></div>{tree}</div>'
if mode == 'static':
    tree = tree + regs     # subjects outside the restyled chain: siblings of #LT inside #LS
tree = f'<div id="LS">{tree}</div>'
for c in reversed(range(len(chunks))):
    tree = f'<div id="ts{c}">{tree}</div>'
meta = dict(P, R=R, offs=[off(i) for i in range(R)], strides=[stride(i) for i in range(R)])
page = ('<!DOCTYPE html>\n<html><head><style>\n' + '\n'.join(css) + '\n</style></head><body>\n' + tree +
        f'\n<script type="application/json" id="params">{json.dumps(meta)}</script>\n</body></html>\n')
open(out, 'w').write(page)
