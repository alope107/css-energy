#!/usr/bin/env python3
"""gen.py METHOD N R [out.html] — a page that looks up register k of an N-entry register file, R readers.

Every frame: --t (registered integer) advances ~16 (a 1000/s linear animation on #clk); #rf holds the registers
--r0..--r{N-1} = tm + i (tm = t mod 1000, so every register changes every frame); reader j computes
k_j = floor((t*t + 3t + 101j) * 0.618…) mod N and --out = r[k_j]. Expected: out = tm + k. check.js verifies it per frame.

Methods (where --out lives: .rd for the if/kf family, its child .o for cq/anchor/grid):
  none     --out: 0 (baseline: registers, clock, k computed, no read)
  direct   --out: var(--r0) (a static read, the O(1) floor)
  flat     one if(style(--k: i): var(--ri); ...) chain
  nest2    two-level if() in one declaration (hi = k div B, lo = k mod B, B = ceil(sqrt N))
  fn2      two-level, the inner level in one @function per group: --out: if(style(--hi: j): --gj(); ...)
  fn3      three levels of @function (B = ceil(cbrt N))
  cq       a rule per entry: @container style(--k: calc(i))  (calc(): Chrome bug 571450199, see REPORT)
           { .o { --out: var(--ri) } } (k on .rd, the container)
  cqn      the same with an owner name (@container rd style(--k: i), .rd { container-name: rd })
  anchor   N anchors (width = r_i px, anchor-name --ai) in #rf; .rd is abs-pos, width: anchor-size(<name by fn2>
           width), an inline-size container; .o reads calc(100cqw / 1px)
  anchorf  the same, the name picked by a flat if()
  grid     #g: grid-template-rows = r_i px; .rd sits in grid-row k+1 (stretched, a size container); .o reads 100cqh
  kf       a keyframe table: @keyframes tab { i/N { --out: var(--ri) } } step-end, paused, animation-delay -(k+0.5)s
  kfu      kf with unregistered registers (the rest of the page alike)
  <m>.s    any method with a static k (k_j = (101j + 7) mod N); the registers still change every frame
  treeB    a B-ary tree of @functions over k's base-B digits (tree8: ceil(log8 N) levels)
  kft      the keyframe table on a view timeline: each reader's subject .sb (in its own N px scroller) sets
           view-timeline-inset from k so progress = (k+0.5)/N; fixed timing, so the animation is never re-created
"""
import math, sys

def page(method, N, R):
    static = method.endswith('.s'); method = method[:-2] if static else method
    B2 = math.ceil(math.sqrt(N)); B3 = math.ceil(N ** (1 / 3) - 1e-9)
    while B3 ** 3 < N: B3 += 1
    reg_registered = method != 'kfu'
    css = []
    css.append('@property --t { syntax: "<integer>"; inherits: true; initial-value: 0; }')
    css.append('@property --tm { syntax: "<integer>"; inherits: true; initial-value: 0; }')
    for nm in ('k', 'hi', 'lo', 'h3', 'm3', 'l3'):
        css.append(f'@property --{nm} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}')
    css.append('@property --out { syntax: "<number>"; inherits: false; initial-value: -1; }')
    if reg_registered:
        css += [f'@property --r{i} {{ syntax: "<number>"; inherits: true; initial-value: 0; }}' for i in range(N)]
    css.append('@keyframes tick { from { --t: 0; } to { --t: 1000000; } }')
    css.append('#clk { animation: tick 1000s linear infinite; }')
    css.append('#rf { position: relative; height: 10px; overflow: hidden; --tm: mod(var(--t), 1000); '
               + ' '.join(f'--r{i}: calc(var(--tm) + {i});' for i in range(N)) + ' }')
    kexpr = f'mod(101 * var(--j) + 7, {N})' if static else \
        f'mod(round(down, (var(--t) * var(--t) + 3 * var(--t) + 101 * var(--j)) * 0.6180339887), {N})'
    css.append(f'.rd {{ display: block; height: 0; --k: {kexpr}; }}')
    css.append('.o { display: block; height: 0; }')
    r = lambda i: f'var(--r{i})'
    body_extra = ''

    def chain(var, items, default='-1'):
        return 'if(' + ' '.join(f'style(--{var}: {i}): {v};' for i, v in items) + f' else: {default})'

    def fn2_defs(leaf, prefix='g'):
        out = []
        for j in range(math.ceil(N / B2)):
            items = [(i, leaf(j * B2 + i)) for i in range(B2) if j * B2 + i < N]
            out.append(f'@function --{prefix}{j}() {{ result: {chain("lo", items)}; }}')
        return out
    def fn2_call(prefix='g'):
        return chain('hi', [(j, f'--{prefix}{j}()') for j in range(math.ceil(N / B2))])
    hilo = f'--hi: round(down, var(--k) / {B2}); --lo: mod(var(--k), {B2});'

    if method == 'none':
        css.append('.rd { --out: 0; }')
    elif method == 'direct':
        css.append('.rd { --out: var(--r0); }')
    elif method == 'flat':
        css.append('.rd { --out: ' + chain('k', [(i, r(i)) for i in range(N)]) + '; }')
    elif method == 'nest2':
        outer = []
        for j in range(math.ceil(N / B2)):
            items = [(i, r(j * B2 + i)) for i in range(B2) if j * B2 + i < N]
            outer.append((j, chain('lo', items)))
        css.append(f'.rd {{ {hilo} --out: ' + chain('hi', outer) + '; }')
    elif method == 'fn2':
        css += fn2_defs(r)
        css.append(f'.rd {{ {hilo} --out: {fn2_call()}; }}')
    elif method == 'fn3':
        G = math.ceil(N / B3 ** 2)
        for a in range(G):
            for bb in range(B3):
                items = [(c, r(a * B3 * B3 + bb * B3 + c)) for c in range(B3) if a * B3 * B3 + bb * B3 + c < N]
                if items: css.append(f'@function --h{a}_{bb}() {{ result: {chain("l3", items)}; }}')
            mids = [(bb, f'--h{a}_{bb}()') for bb in range(B3) if a * B3 * B3 + bb * B3 < N]
            css.append(f'@function --g{a}() {{ result: {chain("m3", mids)}; }}')
        css.append(f'.rd {{ --h3: round(down, var(--k) / {B3 * B3}); --m3: mod(round(down, var(--k) / {B3}), {B3}); '
                   f'--l3: mod(var(--k), {B3}); --out: ' + chain('h3', [(a, f'--g{a}()') for a in range(G)]) + '; }')
    elif method in ('cq', 'cqn'):
        name = 'rd ' if method == 'cqn' else ''
        if method == 'cqn': css.append('.rd { container-name: rd; }')
        css += [f'@container {name}style(--k: calc({i})) {{ .o {{ --out: {r(i)}; }} }}' for i in range(N)]
    elif method in ('anchor', 'anchorf'):
        css.append('.a { display: block; height: 0; }')
        css += [f'.a{i} {{ anchor-name: --a{i}; width: calc({r(i)} * 1px); }}' for i in range(N)]
        if method == 'anchor':
            css += fn2_defs(lambda i: f'--a{i}', 'n')
            sel = f'{hilo} --nm: {fn2_call("n")};'
        else:
            sel = '--nm: ' + chain('k', [(i, f'--a{i}') for i in range(N)], '--a0') + ';'
        css.append(f'.rd {{ position: absolute; top: 0; left: 0; height: 1px; {sel} width: anchor-size(var(--nm) width, 0px); '
                   'container-type: inline-size; }')
        css.append('.o { --out: calc(100cqw / 1px); }')
        body_extra = ''.join(f'<b class="a a{i}"></b>' for i in range(N))
    elif method == 'grid':
        css.append('#g { display: grid; grid-template-columns: 1px; grid-template-rows: '
                   + ' '.join(f'calc({r(i)} * 1px)' for i in range(N)) + '; }')
        css.append('.rd { height: auto; grid-row: calc(var(--k) + 1); grid-column: 1; container-type: size; }')
        css.append('.o { --out: calc(100cqh / 1px); }')
    elif method in ('kf', 'kfu'):
        def pct(i): return f'{100 * i / N:.10f}'.rstrip('0').rstrip('.') + '%'
        css.append('@keyframes tab { ' + ' '.join(f'{pct(i)} {{ --out: {r(i)}; }}' for i in range(N))
                   + f' 100% {{ --out: {r(N - 1)}; }} }}')
        css.append(f'.rd {{ animation: tab {N}s step-end paused both; animation-delay: calc((var(--k) + 0.5) * -1s); }}')
    elif method.startswith('tree'):
        # treeB: a B-ary tree of @functions over the base-B digits of k, most significant first
        Bt = int(method[4:]); L = 1
        while Bt ** L < N: L += 1
        css += [f'@property --d{l} {{ syntax: "<integer>"; inherits: false; initial-value: 0; }}' for l in range(L)]
        def node(lvl, base):            # the subtree covering [base, base + Bt^(lvl+1)), testing digit lvl
            span = Bt ** lvl
            items = []
            for d in range(Bt):
                lo = base + d * span
                if lo >= N: break
                items.append((d, r(lo) if lvl == 0 else f'--n{lvl - 1}_{lo}()'))
                if lvl > 0: node(lvl - 1, lo)
            if lvl < L - 1: css.append(f'@function --n{lvl}_{base}() {{ result: {chain(f"d{lvl}", items)}; }}')
            else: root.append(chain(f'd{lvl}', items))
        root = []; node(L - 1, 0)
        css.append('.rd { ' + ' '.join(f'--d{l}: mod(round(down, var(--k) / {Bt ** l}), {Bt});' for l in range(L))
                   + f' --out: {root[0]}; }}')
    elif method == 'kft':
        def pct(i): return f'{100 * i / N:.10f}'.rstrip('0').rstrip('.') + '%'
        css.append('@keyframes tab { ' + ' '.join(f'{pct(i)} {{ --out: {r(i)}; }}' for i in range(N))
                   + f' 100% {{ --out: {r(N - 1)}; }} }}')
        css.append(f'.rd {{ overflow: hidden; }} .sc {{ position: relative; overflow: hidden; height: {N}px; width: 1px; --k: inherit; }}')
        css.append(f'.sb {{ position: absolute; top: 0; height: 0; width: 1px; --k: inherit; --v: calc({N} - var(--k) - 0.5); '
                   'view-timeline: --vt block; view-timeline-inset: calc(-1px * var(--v)) calc(1px * var(--v)); '
                   'animation: tab auto step-end both; animation-timeline: --vt; }')
    else:
        raise SystemExit(f'unknown method {method}')

    inner = '<div class="sc"><i class="sb"></i></div>' if method == 'kft' else '<i class="o"></i>'
    readers = ''.join(f'<div class="rd" style="--j: {j}">{inner}</div>' for j in range(R))
    if method == 'grid': readers = f'<div id="g">{readers}</div>'
    where = 'o' if method in ('cq', 'cqn', 'anchor', 'anchorf', 'grid') else 'sb' if method == 'kft' else 'rd'
    return (f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>{method}{".s" if static else ""} N={N} R={R}</title>'
            f'<meta name="regidx" content="{method}{".s" if static else ""} {N} {R} {where}">\n<style>\n' + '\n'.join(css)
            + f'\n</style></head><body><div id="clk"><div id="rf">{body_extra}{readers}</div></div></body></html>\n')

if __name__ == '__main__':
    m, n, rr = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    out = sys.argv[4] if len(sys.argv) > 4 else f'pages/{m}-{n}-{rr}.html'
    import os; os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    open(out, 'w').write(page(m, n, rr))
    print(out)
