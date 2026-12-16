#!/usr/bin/env python3
"""gen_bench.py — cost of packed registers vs one value per register (a self-running counter page).

  python3 gen_bench.py <mode> <F> <change> > page.html
mode:  one    one field per view timeline (today): top/left = the value (px), readback @keyframes from H to 0, linear
       pack2  two 12-bit fields per timeline (24 bits: t = a*4096 + b ticks of 1/16 px), unpacked by two animations
              (steps(4096) over the whole range; iteration-count 4096 + steps(4096)), no calc
       pack3  three 8-bit fields per timeline (t = a*65536 + b*256 + c), three animations
       int2   two 12-bit fields per timeline (24 bits), one linear readback into a registered <integer> (exact through
              var()), unpacked in calc: round(down, x/4096) and mod(x, 4096)
       calc2  two 3-digit fields per timeline (x = a*1000 + b px < 1e6), one linear readback, unpacked in calc:
              round(down, x/1000) and mod(x, 1000) on the first level (the mod/round baseline)
F:     number of fields (values), every mode the same; 2 timelines per register element (block + inline)
change: all = every field counts up by 1..3 (mod 250) every pass; one = only field 0 counts, the rest stay 0
Structure (css-physics's): .ts wrappers (24 names each, timeline-scope) > #LS (readback animations) > #L0 (next
state --n<k> = mod(field + stride, 250)) > .regs (one 2^20 px scroller, the register elements).
"""
import os, sys

SPLIT = int(os.environ.get('SPLIT', 1))   # readback animations spread over this many nested elements (round robin)
NORANGE = os.environ.get('NORANGE')     # leave animation-range out (cost probe; only right for one/calc2)
RNG = os.environ.get('RANGE')   # override every animation's animation-range (cost probes: 'normal', or the shifted one)

mode, F, change = sys.argv[1], int(sys.argv[2]), sys.argv[3]
H = 1 << 20          # scroller px; T = 16 H = 2^24 ticks
M = 250
per = {'one': 1, 'pack2': 2, 'pack3': 3, 'calc2': 2, 'int2': 2}[mode]
assert F % (2 * per) == 0
NT = F // per        # timelines
NE = NT // 2         # register elements
stride = [(1 + k % 3) if (change == 'all' or (k == 0 and change == 'one')) else 0 for k in range(F)]   # change 'none': nothing moves

props, ls_anim, kf, l0, regs = [], [], [], [], []
for k in range(F):
    props.append(f'@property --f{k}{{syntax:"<number>";inherits:true;initial-value:0}}')
    props.append(f'@property --n{k}{{syntax:"<number>";inherits:true;initial-value:0}}')
    l0.append(f'--n{k}:mod(round(var(--f{k})) + {stride[k]}, {M})')   # round: a linear readback can come back as 249.9999999 or -1e-10
SH = 'cover calc(0% - 0.03125px) cover calc(100% - 0.03125px)'   # half a tick: field boundaries between ticks
names, counts, tfs, ranges, tls = [], [], [], [], []
for t in range(NT):
    fs = list(range(t * per, t * per + per))
    if mode == 'one':
        k = fs[0]
        kf.append(f'@keyframes a{k}{{from{{--f{k}:{H - 1}}}to{{--f{k}:-1}}}}')   # top = value + 1 px: keeps 0 off the range's end
        names.append(f'a{k}'); counts.append('1'); tfs.append('linear'); ranges.append(RNG or 'normal'); tls.append(f'--t{t}')
    elif mode == 'int2':
        props.append(f'@property --x{t}{{syntax:"<integer>";inherits:true;initial-value:0}}')
        kf.append(f'@keyframes a{t}{{from{{--x{t}:-2}}to{{--x{t}:{(1 << 24) - 2}}}}}')   # t = value + 2 ticks: the first and last tick read wrong
        names.append(f'a{t}'); counts.append('1'); tfs.append('linear'); ranges.append(RNG or 'normal'); tls.append(f'--t{t}')
    elif mode == 'calc2':
        props.append(f'@property --x{t}{{syntax:"<number>";inherits:true;initial-value:0}}')
        kf.append(f'@keyframes a{t}{{from{{--x{t}:{H - 1}}}to{{--x{t}:-1}}}}')
        names.append(f'a{t}'); counts.append('1'); tfs.append('linear'); ranges.append(RNG or 'normal'); tls.append(f'--t{t}')
    else:
        bits = 24 // per
        S = 1 << bits
        for j, k in enumerate(fs):           # field j: period 2^(24 - bits*j), steps S; j = 0 is the high field
            P = 1 << (24 - bits * j)
            kf.append(f'@keyframes a{k}{{from{{--f{k}:0}}to{{--f{k}:{S}}}}}')
            names.append(f'a{k}'); counts.append(str((1 << 24) // P)); tfs.append(f'steps({S}, end)'); ranges.append(RNG or SH)
            tls.append(f'--t{t}')
if mode == 'int2':    # an animated <integer> crosses var() with every digit (Chromium, Firefox): split in calc
    ext = [f'--f{2*t}:round(down, var(--x{t}) / 4096);--f{2*t+1}:mod(var(--x{t}), 4096)' for t in range(NT)]
elif mode == 'calc2':   # extraction declarations on #LS's child level, before the next state: fields from --x
    # round first: a linear readback near 0 comes back as -1.16415e-10 through var() (6 significant digits, not
    # decimals), and round(down)/mod of that give -1 and 999.9999999 (a stuck counter without it)
    ext = [f'--f{2*t}:round(down, round(var(--x{t})) / 1000);--f{2*t+1}:mod(round(var(--x{t})), 1000)' for t in range(NT)]
else:
    ext = []

def pos(t):
    """the subject offset (px) for timeline t, from the next-state fields"""
    fs = list(range(t * per, t * per + per))
    if mode == 'one':
        return f'calc(1px * var(--n{fs[0]}) + 1px)'
    if mode == 'calc2':
        return f'calc(1px * (var(--n{fs[0]}) * 1000 + var(--n{fs[1]})) + 1px)'
    if mode == 'int2':
        return f'calc({H}px - (var(--n{fs[0]}) * 4096 + var(--n{fs[1]}) + 2) * 0.0625px)'
    bits = 24 // per
    tick = ' + '.join(f'var(--n{k}) * {1 << (24 - bits * (j + 1))}' for j, k in enumerate(fs))
    return f'calc({H}px - ({tick}) * 0.0625px)'

for e in range(NE):
    a, b = 2 * e, 2 * e + 1
    regs.append(f'#r{e}{{view-timeline:--t{a} block,--t{b} inline;top:{pos(a)};left:{pos(b)}}}')
nts = -(-NT // 24)
ts = [f'#ts{s}{{timeline-scope:' + ','.join(f'--t{t}' for t in range(s * 24, min(NT, s * 24 + 24))) + '}' for s in range(nts)]

css = '\n'.join(props + kf + ts + [
    ''.join(f'#LS{c}{{animation-name:' + ','.join(names[c::SPLIT]) + ';animation-timeline:' + ','.join(tls[c::SPLIT]) +
    ';animation-duration:auto;animation-fill-mode:both;animation-iteration-count:' + ','.join(counts[c::SPLIT]) +
    ';animation-timing-function:' + ','.join(tfs[c::SPLIT]) + ('' if NORANGE else ';animation-range:' + ','.join(ranges[c::SPLIT])) + '}' for c in range(SPLIT)),
    '#LX{' + ';'.join(ext) + '}' if ext else '',
    '#L0{' + ';'.join(l0) + '}',
    'body{margin:0}.regs{height:1px;width:1px;overflow:hidden}',
    f'.sc{{position:relative;width:{H}px;height:{H}px;overflow:hidden}}',
    '.sc i{position:absolute;top:0;left:0;width:0;height:0}',
    '#out{font:16px monospace}#out::after{content:counter(c);counter-reset:c calc(var(--n0))}',
] + regs)
html = (f'<!DOCTYPE html><html><head><meta charset=utf-8><title>{mode} {F} {change}</title><style>{css}</style></head><body>'
        + ''.join(f'<div class=ts id=ts{s}>' for s in range(nts))
        + ''.join(f'<div id=LS{c}>' for c in range(SPLIT)) + ('<div id=LX>' if ext else '') + '<div id=L0><div id=out></div><div class=regs><div class=sc>'
        + ''.join(f'<i id=r{e}></i>' for e in range(NE))
        + '</div></div></div>' + ('</div>' if ext else '') + '</div>' * SPLIT + '</div>' * nts + '</body></html>')
print(html)
