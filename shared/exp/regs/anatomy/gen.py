#!/usr/bin/env python3
"""Register-tax microbenchmark generator: a css-physics-like page with a solver chain and N view-timeline registers.

  python3 gen.py out.html key=value ...

Structure (defaults mimic css-physics's register layout):
  .ts wrappers (timeline-scope, TS names each) > #LS (reader: one animation per register) > #LT > L0 > ... > L{LV-1}
    > .regs (position:fixed 0x0) > .sc (1e6 px scroller) > <i> subjects (top/left = next state, view-timeline)
A separate clock register (--C, subject #rc under the last level, its own animation on #LS) drives the solver chain,
so the chain changes every pass in every variant (even CHG=0 or WHERE=none).
Keys (default):
  N=256      registers (timelines)
  AX=2       registers per subject (1: block only, 2: block + inline)
  PERSC=0    subjects per scroller (0: all in one)
  LV=16      solver levels below #LT
  LP=32      registered inherited props declared per level (each depends on the clock)
  CHG=1      registers count (+stride each pass); 0: they hold their value
  CHGK=1     only registers r with r % CHGK == 0 count (the rest hold)
  WB=1       last level declares one writeback prop --N<r> per register and subjects read it (css-physics);
             0: subjects compute next from var(--X<r>) directly
  WBINH=1    writeback props inherited (1) or non-inherited + explicit 'inherit' on the subject (0)
  WHERE=in   in: .regs under the last level; out: .regs outside the solver (child of the innermost .ts, before #LS),
             fed nothing from the solver (static subjects, next = constant: read-only cost of timelines+animations);
             none: no subjects and no animations (solver only)
  RB=1       readback: the reader animations exist (0: subjects but no view-timeline / animations)
  TS=48      names per .ts wrapper (0: one flat wrapper with all names)
  READERS=1  reader elements nested (#LS, #LS1, ...), animations split evenly among them
  KF=2       keyframes per animation (2: from/to; more: linear intermediate stops)
  RANGE=     animation-range value ('' = not set)
  EXTRA=0    extra unused @property registrations
  EXTRAINH=1 those inherit (1) or not (0)
  SUBPOS=absolute  subject position
  SUBCONTAIN=      subject contain value
  SCCONTAIN=       scroller contain value
  SCSIZE=1000000   scroller size px (values are scaled to it)
  SCPOS=absolute   scroller position
  REGSPOS=fixed    .regs position
  SUBDISP=         subject display
  VIS=hidden       .regs visibility
  SIMPLE=0         1: subject offset calc(HS px - v * (HS+1)/HI px), no clamp (fill-mode both clamps the read)
  INLINE=0         1: subject declarations in style attributes instead of #r<s> rules
  TOPVAR=0         1: the last level computes each subject offset as a registered inherited <length> --P<r>, subjects
                   only say top: var(--P<r>) (needs WB=1)
"""
import sys

def opts(argv):
    o = dict(N=256, AX=2, PERSC=0, LV=16, LP=32, CHG=1, WB=1, WBINH=1, WHERE='in', RB=1, TS=48, READERS=1, KF=2,
             RANGE='', EXTRA=0, EXTRAINH=1, SUBPOS='absolute', SUBCONTAIN='', SCCONTAIN='', SCSIZE=1000000,
             SCPOS='absolute', REGSPOS='fixed', SUBDISP='', VIS='hidden', MOD=1000, TOPVAR=0, CHGK=1, SIMPLE=0, INLINE=0)
    for a in argv:
        k, v = a.split('=', 1)
        if k not in o: sys.exit('unknown key ' + k)
        o[k] = type(o[k])(v) if not isinstance(o[k], str) else v
    return o

def gen(o):
    N, AX, LV, LP = o['N'], o['AX'], o['LV'], o['LP']
    HS = o['SCSIZE']; HI = 1024; MOD = o['MOD']
    css = []; P = css.append
    P('/* register-tax microbenchmark: ' + ' '.join(f'{k}={v}' for k, v in o.items()) + ' */')
    # registrations
    for r in range(N):
        P(f'@property --X{r}{{syntax:"<number>";inherits:true;initial-value:0}}')
    if o['WB'] and o['WHERE'] == 'in':
        inh = 'true' if o['WBINH'] else 'false'
        for r in range(N):
            if o['TOPVAR']: P(f'@property --P{r}{{syntax:"<length>";inherits:{inh};initial-value:0px}}')
            else: P(f'@property --N{r}{{syntax:"<number>";inherits:{inh};initial-value:0}}')
    for k in range(LV):
        for j in range(LP):
            P(f'@property --l{k}_{j}{{syntax:"<number>";inherits:true;initial-value:0}}')
    einh = 'true' if o['EXTRAINH'] else 'false'
    for e in range(o['EXTRA']):
        P(f'@property --e{e}{{syntax:"<number>";inherits:{einh};initial-value:0}}')
    stride = lambda r: (r % 7) + 1 if o['CHG'] and r % o['CHGK'] == 0 else 0
    P('@property --C{syntax:"<number>";inherits:true;initial-value:0}')
    P('@property --NC{syntax:"<number>";inherits:true;initial-value:0}')
    P(f'@keyframes qc{{from{{--C:0}}to{{--C:{HI}}}}}')
    readers = o['READERS'] if o['WHERE'] != 'none' and o['RB'] else 0
    # keyframes
    kf = o['KF']
    if readers:
        for r in range(N):
            stops = ''.join(f'{round(100*i/(kf-1),4)}%{{--X{r}:{HI*i/(kf-1)}}}' for i in range(kf))
            P(f'@keyframes q{r}{{{stops}}}')
        # timeline scopes
    names = ['--tc'] + ([f'--t{r}' for r in range(N)] if readers else [])
    TS = o['TS'] or len(names)
    groups = [names[i:i+TS] for i in range(0, len(names), TS)]
    if True:
        for g, ns in enumerate(groups):
            P(f'#ts{g}{{timeline-scope:{",".join(ns)}}}')
        # readers
        per = [list(range(N))[i::readers] for i in range(readers)] if readers else [[]]
        for i, rs in enumerate(per):
            nm = '#LS' if i == 0 else f'#LS{i}'
            an = ['qc'] if i == 0 else []
            tl = ['--tc'] if i == 0 else []
            if readers: an += [f'q{r}' for r in rs]; tl += [f'--t{r}' for r in rs]
            rng = f'animation-range:{o["RANGE"]};' if o['RANGE'] else ''
            P(f'{nm}{{animation-name:{",".join(an)};animation-duration:auto;animation-timing-function:linear;'
              f'animation-fill-mode:both;animation-timeline:{",".join(tl)};{rng}}}')
    P('.lv{position:absolute;inset:0;pointer-events:none}')
    # solver chain: level k prop j = f(level k-1 prop j, clock)
    for k in range(LV):
        decl = []
        for j in range(LP):
            prev = f'var(--l{k-1}_{j})' if k else f'{j}'
            decl.append(f'--l{k}_{j}:calc(mod({prev} * 1.0001 + var(--C) * 0.5 + {j}, 997))')
        if k == LV - 1:
            decl.append(f'--NC:mod(round(var(--C) + 1), {MOD})')
        if k == LV - 1 and o['WB'] and o['WHERE'] == 'in':
            for r in range(N):
                if o['TOPVAR']:
                    decl.append(f'--P{r}:calc(({HS} - clamp(0, (mod(round(var(--X{r}) + {stride(r)}), {MOD})) / {HI}, 1) * {HS + 1}) * 1px)')
                else:
                    decl.append(f'--N{r}:mod(round(var(--X{r}) + {stride(r)}), {MOD})')
        P(f'#L{k}{{{";".join(decl)}}}')
    # registers
    P(f'.regs{{position:{o["REGSPOS"]};left:0;top:0;width:0;height:0;overflow:clip;visibility:{o["VIS"]}}}')
    sc = f'.sc{{position:{o["SCPOS"]};left:0;top:0;width:{HS}px;height:{HS}px;overflow:hidden;'
    if o['SCCONTAIN']: sc += f'contain:{o["SCCONTAIN"]};'
    P(sc + '}')
    sub = f'.regs i{{position:{o["SUBPOS"]};width:1px;height:1px;'
    if o['SUBCONTAIN']: sub += f'contain:{o["SUBCONTAIN"]};'
    if o['SUBDISP']: sub += f'display:{o["SUBDISP"]};'
    P(sub + '}')
    P(f'#rc{{view-timeline:--tc block;top:calc(({HS} - clamp(0, (var(--NC)) / {HI}, 1) * {HS + 1}) * 1px)}}')
    nsub = 0 if o['WHERE'] == 'none' else (N + AX - 1) // AX
    def val(r):
        if o['WHERE'] == 'out':
            return f'{(r * 37) % MOD}'
        if o['WB']:
            return f'var(--N{r})'
        return f'mod(round(var(--X{r}) + {stride(r)}), {MOD})'
    inl = {}
    for s in range(nsub):
        rs = list(range(s * AX, min(N, s * AX + AX)))
        d = []
        if readers:
            d.append('view-timeline:' + ','.join(f'--t{r} {"block" if i == 0 else "inline"}' for i, r in enumerate(rs)))
        if o['WB'] and not o['WBINH'] and o['WHERE'] == 'in':
            d += [f'--{"P" if o["TOPVAR"] else "N"}{r}:inherit' for r in rs]
        for i, r in enumerate(rs):
            prop = 'top' if i == 0 else 'left'
            if o['TOPVAR'] and o['WHERE'] == 'in':
                d.append(f'{prop}:var(--P{r})'); continue
            if o['SIMPLE']:
                d.append(f'{prop}:calc({HS}px - {val(r)} * {(HS + 1) / HI}px)')
            else:
                d.append(f'{prop}:calc(({HS} - clamp(0, ({val(r)}) / {HI}, 1) * {HS + 1}) * 1px)')
        if o['INLINE']: inl[s] = ';'.join(d)
        else: P(f'#r{s}{{{";".join(d)}}}')
    # DOM
    h = []
    for g in range(len(groups)):
        h.append(f'<div class="lv" id="ts{g}">')
    def regs_html():
        if not nsub: return ''
        out = []
        per = o['PERSC'] or nsub
        for s0 in range(0, nsub, per):
            out.append('<div class="sc">' + ''.join((f'<i style="{inl[s]}"></i>' if s in inl else f'<i id="r{s}"></i>') for s in range(s0, min(nsub, s0 + per))) + '</div>')
        return '<div class="regs">' + ''.join(out) + '</div>'
    if o['WHERE'] == 'out':
        h.append(regs_html())
    for i in range(max(1, readers)):
        h.append(f'<div class="lv" id="{"LS" if i == 0 else f"LS{i}"}">')
    h.append('<div class="lv" id="LT">')
    for k in range(LV):
        h.append(f'<div class="lv" id="L{k}">')
    if o['WHERE'] == 'in':
        h.append(regs_html())
    h.append('<div class="regs"><div class="sc"><i id="rc"></i></div></div>')
    h.append('</div>' * (LV + 1 + max(1, readers) + len(groups)))
    return ('<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>regtax</title><style>\n' + '\n'.join(css) +
            '\n</style></head><body>' + ''.join(h) + '</body></html>\n')

if __name__ == '__main__':
    o = opts(sys.argv[2:])
    open(sys.argv[1], 'w').write(gen(o))
