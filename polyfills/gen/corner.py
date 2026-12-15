#!/usr/bin/env python3
"""src/corner-shape.css: corner-shape (CSS Borders 4; Chrome 139, Safari 26.x, not Firefox) as clip-path: shape().

Every corner is superellipse(K): bevel 0, round 1, squircle 2, scoop -1, notch -infinity, square infinity. With n =
2^|K| the curve is ((R - x) / R)^n + ((R - y) / R)^n = 1 inside the corner's R x R box (K < 0: the same curve
mirrored across the box's diagonal, bulging inwards). Each corner is drawn as

    line to A, curve to B with c1 / c2, line to E

  - the cubic's control points sit k*R' along the edges of the box left after a straight run of a*R (R' = R - aR):
    k = min((8 * 2^(-1/n) - 4) / 3, 1 - 0.9/n), and a is what then puts the curve's midpoint exactly on the
    superellipse: a = 1 - 8m / (4 - 3k), m = 1 - 2^(-1/n). (The first term alone is the exact-midpoint cubic with no
    straight run: 0.5523 for a circle, 0 for a bevel.) A numeric fit of k gave this rule; the largest radial error is
    0.16% of R for K >= 1 and 1% for 0 < K < 1. As K grows a -> 1, so square and notch come out exact.
For K >= 0 the control points move towards the corner point; for K < 0 towards the box's inner corner.

  python3 gen/corner.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'shared', 'py'))
import csslabel as L

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'src', 'corner-shape.css')

# corner: name, O (as (x, y) CSS expressions), e1 (unit vector towards the previous edge), e2 (towards the next)
CORNERS = [
    ('tr', ('100%', '0px'), (-1, 0), (0, 1)),
    ('br', ('100%', '100%'), (0, -1), (-1, 0)),
    ('bl', ('0px', '100%'), (1, 0), (0, -1)),
    ('tl', ('0px', '0px'), (0, 1), (1, 0)),
]


def pt(o, terms):
    """o + sum(coef * vec): terms are (coef_expr, (vx, vy)); returns 'x y' with calc()."""
    out = []
    for axis in (0, 1):
        s = o[axis]
        for coef, v in terms:
            if v[axis]:
                s += f' {"+" if v[axis] > 0 else "-"} {coef}'
        out.append(f'calc({s})')
    return ' '.join(out)


def corner_cmds(name, o, e1, e2):
    R, P, Q, A, KK = (f'var(--_cs-{x}-{name})' for x in ('r', 'p', 'q', 'a', 'k'))
    # S = O + R e1, E = O + R e2; d1 = p(-e1) + q e2, d2 = p(-e2) + q e1
    neg = lambda v: (-v[0], -v[1])
    S = [(R, e1)]
    E = [(R, e2)]
    d1 = [(P, neg(e1)), (Q, e2)]
    d2 = [(P, neg(e2)), (Q, e1)]
    scale = lambda terms, f: [(f'{f} * {c}', v) for c, v in terms]
    Aa = S + scale(d1, f'{A} * {R}')
    Bb = E + scale(d2, f'{A} * {R}')
    c1 = Aa + scale(d1, f'{KK} * {R} * (1 - {A})')
    c2 = Bb + scale(d2, f'{KK} * {R} * (1 - {A})')
    return [f'line to {pt(o, S)}', f'line to {pt(o, Aa)}', f'curve to {pt(o, Bb)} with {pt(o, c1)} / {pt(o, c2)}', f'line to {pt(o, E)}']


def build():
    gen = 'polyfills/gen/corner.py'
    css = [L.header(gen, 'polyfills/README.md#corner-shape'),
           '''/* corner-shape.css — corner-shape and superellipse() (CSS Borders 4) for browsers without them (Firefox).

   Spec:      border-radius: 24px; corner-shape: squircle;
   Polyfill:  --corner-radius: 24px; --corner-shape: var(--squircle);     (or a number: superellipse(K) is K)

   Keywords as numbers, on :root: --round 1, --squircle 2, --bevel 0, --scoop -1, --notch -1000, --square 1000.
   Per corner: --corner-tl-shape, --corner-tr-shape, --corner-br-shape, --corner-bl-shape and
   --corner-tl-radius etc. (each defaults to --corner-shape / --corner-radius). One radius per corner (no
   elliptical corners). Use --corner-radius instead of border-radius: where corner-shape is native it becomes
   border-radius, and the native property draws the shape.

   The fallback is a clip-path, so it shapes the background and content but clips borders, outlines and
   box-shadow: put a shadow on a wrapper with filter: drop-shadow(). Neither --corner-shape nor --corner-radius
   inherits.

   Prior art: Temani Afif's clip-path: shape() squircle (css-tip.com/squircle); hyperellipse
   (github.com/mikhailmogilnikov/hyperellipse) is a JS polyfill with SVG paths. This one is CSS only and covers
   every superellipse(K), per corner. */''',
           L.section('Registered properties', 'universal syntax, not inherited: unset means no shape')]
    for p in ['corner-shape', 'corner-radius'] + [f'corner-{c}-{w}' for c in ('tl', 'tr', 'br', 'bl') for w in ('shape', 'radius')]:
        css.append(f"@property --{p} {{ syntax: '*'; inherits: false; }}")
    css += [L.section('Keywords'),
            ':root { --round: 1; --squircle: 2; --bevel: 0; --scoop: -1; --notch: -1000; --square: 1000; }',
            L.section('Native', 'unset helpers fall back to revert-layer, in a layer of their own: other rules stay'),
            '/* native */@supports (corner-shape: superellipse(2)) {\n  :where(*) {\n'
            + ''.join(f'    --_csr-{c}: var(--corner-{c}-radius, var(--corner-radius));\n'
                      f'    --_css-{c}: superellipse(var(--corner-{c}-shape, var(--corner-shape)));\n'
                      for c in ('tl', 'tr', 'br', 'bl'))
            + '  }\n  @layer polyfill.corner-shape {\n    :where(*) {\n'
            + ''.join(f'      border-{n}-radius: var(--_csr-{c}, revert-layer);\n'
                      f'      corner-{n}-shape: var(--_css-{c}, revert-layer);\n'
                      for c, n in (('tl', 'top-left'), ('tr', 'top-right'), ('br', 'bottom-right'), ('bl', 'bottom-left')))
            + '    }\n  }\n}/* /native */',
            L.section('Fallback: clip-path'),
            '@supports not (corner-shape: superellipse(2)) /* fallback */ {',
            '  ' + L.group('Per-corner parameters: radius, direction (p towards the corner, q towards the box), k, a'),
            '  :where(*) {']
    for c in ('tl', 'tr', 'br', 'bl'):
        K = f'var(--corner-{c}-shape, var(--corner-shape))'
        css += [f'    --_cs-r-{c}: var(--corner-{c}-radius, var(--corner-radius));',
                f'    --_cs-n-{c}: pow(2, abs({K}));',
                f'    --_cs-p-{c}: calc((1 + sign({K})) / 2);',
                f'    --_cs-q-{c}: calc((1 - sign({K})) / 2);',
                f'    --_cs-k-{c}: clamp(0, min((8 * pow(2, -1 / var(--_cs-n-{c})) - 4) / 3, 1 - 0.9 / var(--_cs-n-{c})), 1);',
                f'    --_cs-a-{c}: clamp(0, 1 - 8 * (1 - pow(2, -1 / var(--_cs-n-{c}))) / (4 - 3 * var(--_cs-k-{c})), 1);']
    css += ['  ' + L.group('The path, clockwise from the top-left corner\'s end')]
    cmds = []
    for name, o, e1, e2 in CORNERS:
        cmds += corner_cmds(name, o, e1, e2)
    start = 'calc(0px + var(--_cs-r-tl)) 0px'
    css.append('    --_cs-path: shape(from ' + start + ',\n      ' + ',\n      '.join(cmds) + ',\n      close);')
    css += ['  }', '  @layer polyfill.corner-shape { :where(*) { clip-path: var(--_cs-path, revert-layer); } }', '}']
    text = '\n'.join(css) + '\n'
    L.check(text, gen)
    return text


if __name__ == '__main__':
    t = build()
    open(OUT, 'w').write(t)
    print(f'wrote src/corner-shape.css ({len(t):,} bytes)')
