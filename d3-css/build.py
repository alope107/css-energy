#!/usr/bin/env python3
"""d3.css: data-driven charts in pure CSS. Writes d3.css (the library) and index.html (the gallery).

  python3 build.py            # d3.css + index.html beside this file

How it works: README.md. The page runs no script; data sits in HTML attributes (data-v, data-x, data-label) and the
stylesheet does what d3's modules do: extents, nice domains, scales, ticks, axes, shapes and layouts.
"""
import html, math, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'shared', 'py'))
import csslabel as L  # noqa: E402

MAXTICKS = 16          # tick labels an axis can print (0..15 steps); --ticks 5 gives at most ~9

# --------------------------------------------------------------------------------------------------------------------
# Expressions. Lengths measured by layout are read with anchor-size(); a length divided by var(--unit) is the number.
# --------------------------------------------------------------------------------------------------------------------
U = 'var(--unit)'
EXT_W, EXT_H = 'anchor-size(--d3-ext width)', 'anchor-size(--d3-ext height)'
# the domain's top: the axis element's size (a nice number) when the chart has one, else the raw extent
XD = f'anchor-size(--d3-x width, {EXT_W})'
YD = f'anchor-size(--d3-y height, {EXT_H})'
PW, PH = 'var(--d3-pw)', 'var(--d3-ph)'
PX = f'calc(var(--ml) + {PW} * var(--x) * {U} / {XD})'
PY = f'calc(var(--mt) + {PH} - {PH} * var(--v) * {U} / {YD})'


def step(m, n='var(--ticks)'):
    """d3.tickIncrement(0, m, n) as a calc() number: 1, 2 or 5 times a power of ten, about m/n."""
    s0 = f'(({m}) / {n})'
    mag = f'pow(10, round(down, log({s0}, 10), 1))'
    e = f'({s0} / {mag})'
    f = (f'(1 + (sign({e} - 1.41421356) + 1) / 2 + (sign({e} - 3.16227766) + 1) * 1.5'
         f' + (sign({e} - 7.07106781) + 1) * 2.5)')
    return f'({f} * {mag})'


def nice(m, n='var(--ticks)'):
    """d3's scale.nice(): m rounded up to a multiple of its tick step."""
    return f'round(up, {m}, {step(m, n)})'


def tick_counters():
    """counter-reset for the tick labels: i<k> integer part, f<k> fraction digits of k * step (scaled by --d3-g)."""
    out = []
    for k in range(MAXTICKS):
        t = f'round({k} * var(--d3-ss) * var(--d3-p10))'
        out.append(f'i{k} calc(round(down, {t} / var(--d3-p10), 1)) '
                   f'f{k} calc({t} - round(down, {t} / var(--d3-p10), 1) * var(--d3-p10))')
    return ' '.join(out)


def tick_content(order):
    """content: one tick label per line, in the given order, for 0, 1 and 2 decimals."""
    def lines(fmt):
        return ' "\\A" '.join('"0"' if k == 0 else fmt(k) for k in order)
    d0 = lines(lambda k: f'counter(i{k}) var(--d3-sfx)')
    d1 = lines(lambda k: f'counter(i{k}) "." counter(f{k}) var(--d3-sfx)')
    d2 = lines(lambda k: f'counter(i{k}) "." counter(f{k}, decimal-leading-zero) var(--d3-sfx)')
    return f'if(style(--d3-dd: 0): {d0}; style(--d3-dd: 1): {d1}; else: {d2})'


PALETTE = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
SEQ = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']


def css():
    out = [L.header('d3-css/build.py', 'd3-css/README.md')]
    add = out.append

    add(L.section('Registered properties', 'typed so they compute once, inherit as numbers and transition'))
    for name, syn, init in [('--v', '<number>', '0'), ('--x', '<number>', '0'), ('--d3-pw', '<length>', '0px'),
                            ('--d3-ph', '<length>', '0px'), ('--d3-dx', '<length>', '16px'),
                            ('--d3-top', '<number>', '1'), ('--d3-step', '<number>', '1'),
                            ('--d3-nt', '<integer>', '0'), ('--d3-g', '<integer>', '0'), ('--d3-dd', '<integer>', '0'),
                            ('--d3-ss', '<number>', '1'), ('--d3-p10', '<number>', '1'), ('--d3-L', '<length>', '0px'),
                            ('--d3-a0', '<number>', '0'), ('--d3-a1', '<number>', '0'), ('--d3-R', '<length>', '0px')]:
        add(f'@property {name} {{ syntax: "{syn}"; inherits: true; initial-value: {init}; }}')

    add(L.section('Figure', 'the chart box: a size container, a grid whose one cell holds the data lists, '
                  'and ::before, the extent (stretched over that cell: its width is the largest x, its height '
                  'the largest y, in --unit)'))
    pal = ' '.join(f'--c{i + 1}: {c};' for i, c in enumerate(PALETTE))
    add(f""".d3 {{
  --unit: 1px; --ticks: 5; --mt: 16px; --mr: 20px; --mb: 28px; --ml: 44px;
  --ink: #191919; --ink-2: #666; --axis: #8a8a8a; --grid: #ececec; --surface: #fff; --other: #9c9c9c;
  {pal}
  position: relative; display: grid; grid-template: max-content / max-content; container-type: size;
  anchor-scope: all; overflow: clip; block-size: var(--height, 300px); margin: 0; background: var(--surface);
  font: 11px/1.3 system-ui, -apple-system, "Segoe UI", sans-serif; color: var(--ink-2);
  font-variant-numeric: tabular-nums;
}}
.d3::before {{ content: ""; grid-area: 1 / 1; anchor-name: --d3-ext; }}
.d3 > * {{ --d3-pw: calc(100cqw - var(--ml) - var(--mr)); --d3-ph: calc(100cqh - var(--mt) - var(--mb)); }}
.d3 > ol, .d3 > ul {{ grid-area: 1 / 1; place-self: start; margin: 0; padding: 0; list-style: none; }}
.d3 > figcaption {{ position: absolute; inset: 0 auto auto var(--ml); font-weight: 600; color: var(--ink); }}""")

    add(L.group('Data', 'every datum is an li: data-v (y, the value), data-x (x; default: its index), data-label'))
    add(f""".d3 li {{ --v: attr(data-v type(<number>), 0); --x: calc(sibling-index() - 1); --d3-label: attr(data-label); --d3-vs: attr(data-v);
  transition: --v .7s cubic-bezier(.3, .7, .3, 1), --x .7s cubic-bezier(.3, .7, .3, 1); }}
.d3 li[data-x] {{ --x: attr(data-x type(<number>), 0); }}""")
    add(L.group('Transitions', 'd3-transition: a checked .d3-v2 / .d3-v3 before the figure swaps in data-v2 / '
                'data-v3; --v is registered, so marks, extents and nice domains move with it'))
    add(""".d3-v2:checked ~ .d3 li[data-v2] { --v: attr(data-v2 type(<number>), 0); }
.d3-v3:checked ~ .d3 li[data-v3] { --v: attr(data-v3 type(<number>), 0); }
.d3-sort:checked ~ .d3.bar li { order: calc(-1 * round(var(--v) * 1000)); }""")

    add(L.section('Axes', 'd3-axis and scale.nice(): .axis.y and .axis.x are size containers as big as the nice '
                  'domain (in --unit); marks read their size with anchor-size(), their pseudo-elements read it '
                  'with container units and print the ticks with counters'))
    ym = f'max(1e-9, {EXT_H} / {U})'
    xm = f'max(1e-9, {EXT_W} / {U})'
    add(f""".d3 > .axis {{ position: absolute; inset: 0 auto auto 0; inline-size: 0; block-size: 0; container-type: size;
  pointer-events: none; }}
.d3 > .axis.y {{ anchor-name: --d3-y; block-size: calc({nice(ym)} * {U}); }}
.d3 > .axis.x {{ anchor-name: --d3-x; inline-size: calc({nice(xm)} * {U}); }}
.d3 > .axis::before, .d3 > .axis::after {{ content: ""; position: absolute; box-sizing: border-box;
  --d3-step: calc({step('var(--d3-top)')});
  --d3-nt: round(var(--d3-top) / var(--d3-step));
  --d3-g: clamp(0, round(down, (log(var(--d3-top), 10) - 1) / 3, 1), 3);
  --d3-ss: calc(var(--d3-step) / pow(1000, var(--d3-g)));
  --d3-dd: clamp(0, -1 * round(down, log(var(--d3-ss), 10) + 1e-9, 1), 2);
  --d3-p10: pow(10, var(--d3-dd));
  --d3-sfx: if(style(--d3-g: 1): "k"; style(--d3-g: 2): "M"; style(--d3-g: 3): "B"; else: "");
}}
.d3 > .axis.y::before, .d3 > .axis.y::after {{ --d3-top: calc(100cqh / {U}); --d3-L: calc({PH} * var(--d3-step) / var(--d3-top)); }}
.d3 > .axis.x::before, .d3 > .axis.x::after {{ --d3-top: calc(100cqw / {U}); --d3-L: calc({PW} * var(--d3-step) / var(--d3-top)); }}""")
    add(L.group('Tick labels', 'one ::before per axis: a line per tick, line-height = the tick spacing; '
                'the y labels stack upwards from the baseline, the x labels are columns'))
    add(f""".d3 > .axis::before {{ counter-reset: {tick_counters()}; white-space: pre; overflow: clip; }}
.d3 > .axis.y::before {{ content: {tick_content(range(MAXTICKS - 1, -1, -1))};
  inset-inline-start: 0; inline-size: calc(var(--ml) - 8px); text-align: end;
  inset-block-start: calc(var(--mt) - var(--d3-L) / 2); block-size: calc({PH} + var(--d3-L)); line-height: var(--d3-L);
  display: flex; flex-direction: column; justify-content: flex-end; }}
.d3 > .axis.x::before {{ content: {tick_content(range(MAXTICKS))};
  inset-inline-start: calc(var(--ml) - var(--d3-L) / 2); inline-size: calc((var(--d3-nt) + 1) * var(--d3-L));
  inset-block-start: calc(var(--mt) + {PH} + 6px); block-size: 1.3em; text-align: center;
  columns: calc(var(--d3-nt) + 1); column-gap: 0; column-fill: auto; }}""")
    add(L.group('Grid lines', 'hairlines every tick (a repeating gradient with the tick spacing), the baseline darker'))
    add(f""".d3 > .axis::after {{ z-index: -1; }}
.d3 > .axis.y::after {{ inset-inline-start: var(--ml); inline-size: {PW};
  inset-block-start: calc(var(--mt) - .5px); block-size: calc({PH} + 1px);
  background: linear-gradient(var(--axis), var(--axis)) bottom / 100% 1px no-repeat,
    repeating-linear-gradient(to top, var(--grid) 0 1px, transparent 1px var(--d3-L)); }}
.d3 > .axis.x::after {{ inset-block-start: var(--mt); block-size: {PH};
  inset-inline-start: calc(var(--ml) - .5px); inline-size: calc({PW} + 1px);
  background: repeating-linear-gradient(to right, var(--grid) 0 1px, transparent 1px var(--d3-L)); }}
.d3 > .axis.x::after {{ background: linear-gradient(var(--axis), var(--axis)) left / 1px 100% no-repeat,
    repeating-linear-gradient(to right, var(--grid) 0 1px, transparent 1px var(--d3-L)); }}""")

    add(L.section('Bar chart', 'd3.scaleBand: the list is a flex row as wide as the plot, each li a band as tall '
                  'as its value (so the row is as tall as the largest); ::before draws the bar, ::after the label'))
    add(f""".d3.bar {{ --mt: 28px; }}
.d3.bar > ol {{ display: flex; align-items: flex-start; inline-size: {PW}; margin-inline-start: var(--ml);
  visibility: hidden; }}
.d3.bar li {{ flex: 1 1 0; block-size: calc(var(--v) * {U}); anchor-name: --d3-band; anchor-scope: --d3-band; }}
.d3.bar li::before, .d3.bar li::after {{ position: absolute; visibility: visible; }}
.d3.bar li::before {{ content: ""; box-sizing: border-box;
  inset-inline-start: anchor(--d3-band center); translate: -50% 0;
  inline-size: calc(min(var(--bar, 24px), anchor-size(--d3-band width) * .8) + 12px);
  inset-block-end: var(--mb); block-size: calc({PH} * var(--v) * {U} / {YD});
  border-inline: 6px solid transparent; background: var(--c1) padding-box;
  border-radius: 10px 10px 0 0 / 4px 4px 0 0; }}
.d3.bar li:hover::before {{ background-color: color-mix(in oklab, var(--c1), #000 18%); }}
.d3.bar li::after {{ content: attr(data-label); white-space: nowrap; inset-inline-start: anchor(--d3-band center);
  translate: -50% 0; inset-block-start: calc(var(--mt) + {PH} + 6px); }}
.d3.bar li:hover::after {{ content: attr(data-label) " " attr(data-v); inset-block-start: auto;
  inset-block-end: calc(var(--mb) + {PH} * var(--v) * {U} / {YD} + 4px); color: var(--ink); font-weight: 600;
  background: var(--surface); padding: 1px 5px; border-radius: 3px; box-shadow: 0 1px 4px #0003; }}""")

    add(L.section('Line, area and scatter', 'd3.line, d3.area: the list is a grid whose li all share one cell, '
                  'each as wide as x and as tall as y, so the cell is the x and y extents; ::after is the point '
                  '(and the hover band); ::before the segment from the previous point, found as the last '
                  'absolutely positioned --d3-pt before it in tree order'))
    add(f""".d3:is(.line, .area, .scatter) > ol {{ display: grid; visibility: hidden; anchor-scope: --d3-pt;
  clip-path: inset(calc(var(--mt) - 6px) calc(100% - var(--ml) - {PW} - 8px) calc(100% - var(--mt) - {PH}) calc(var(--ml) - 8px));
  --d3-dx: calc({PW} / max(1, sibling-count() - 1)); }}
.d3:is(.line, .area, .scatter) li {{ grid-area: 1 / 1; inline-size: calc(var(--x) * {U}); block-size: calc(var(--v) * {U});
  --d3-dx: calc({PW} / max(1, sibling-count() - 1)); }}
.d3:is(.line, .area) li[data-x] {{ --d3-dx: 16px; }}
.d3:is(.line, .area, .scatter) li::before, .d3:is(.line, .area, .scatter) li::after {{ position: absolute; visibility: visible; }}
.d3 > ol:nth-of-type(8n + 1) {{ --c: var(--c1); }} .d3 > ol:nth-of-type(8n + 2) {{ --c: var(--c2); }}
.d3 > ol:nth-of-type(8n + 3) {{ --c: var(--c3); }} .d3 > ol:nth-of-type(8n + 4) {{ --c: var(--c4); }}
.d3 > ol:nth-of-type(8n + 5) {{ --c: var(--c5); }} .d3 > ol:nth-of-type(8n + 6) {{ --c: var(--c6); }}
.d3 > ol:nth-of-type(8n + 7) {{ --c: var(--c7); }} .d3 > ol:nth-of-type(8n + 8) {{ --c: var(--c8); }}
""")
    add(L.group('Points', 'a band as wide as the x step and twice the plot height, centred on the point: its '
                'centre is the anchor the next segment starts from; it carries the hover crosshair, the dot and '
                'the tooltip'))
    add(f""".d3:is(.line, .area) li::after {{ anchor-name: --d3-pt; content: attr(data-label) "  " attr(data-v);
  inset-inline-start: calc({PX} - var(--d3-dx) / 2); inline-size: var(--d3-dx);
  inset-block-start: calc({PY} - {PH}); block-size: calc(2 * {PH});
  display: flex; align-items: center; padding-inline-start: calc(var(--d3-dx) / 2 + 9px); box-sizing: border-box;
  white-space: pre; color: transparent; font-weight: 600; z-index: 1;
  background: radial-gradient(circle at 50% 50%, var(--c) 1px, transparent 1.6px); }}
.d3:is(.line, .area).dots li::after, .d3:is(.line, .area) li:hover::after {{
  background: radial-gradient(circle at 50% 50%, var(--c) 3.5px, var(--surface) 4px 5.5px, transparent 6px); }}
.d3:is(.line, .area) li:hover::after {{ color: var(--ink); z-index: 2;
  text-shadow: 0 0 3px var(--surface), 0 0 3px var(--surface), 0 0 3px var(--surface);
  background: radial-gradient(circle at 50% 50%, var(--c) 3.5px, var(--surface) 4px 5.5px, transparent 6px),
    linear-gradient(var(--axis), var(--axis)) center / 1px 100% no-repeat; }}
.d3:is(.line, .area) li:nth-last-child(-n + 3):hover::after {{ justify-content: flex-end; padding-inline: 0 calc(var(--d3-dx) / 2 + 9px); }}""")
    add(L.group('Segments', 'the box spans x from the previous point to this one, and y from the previous point '
                'minus the plot height to this point plus the plot height: so in its own coordinates the previous '
                'point is at (0, plot height) and this one at (100%, 100% - plot height), whatever the scale'))
    w = '1px'   # half the stroke width
    S = (f'transparent calc(50% - {w} - .5px), var(--c) calc(50% - {w} + .5px) calc(50% + {w} - .5px), '
         f'transparent calc(50% + {w} + .5px)')
    stroke = (f'linear-gradient(to top right, {S}) 50% 50% / calc(100% * 1000) calc((100% - 2 * {PH}) * 1000) no-repeat, '
              f'linear-gradient(to bottom right, {S}) 50% 50% / calc(100% * 1000) calc((2 * {PH} - 100%) * 1000) no-repeat, '
              f'linear-gradient(var(--c), var(--c)) 50% 50% / 100% '
              f'max(0px, calc(2 * {w} - 1000 * max(100% - 2 * {PH}, 2 * {PH} - 100%))) no-repeat')
    add(f""".d3:is(.line, .area) li:not(:first-child)::before {{ content: ""; pointer-events: none;
  inset-inline-start: anchor(--d3-pt center); inset-inline-end: calc(100% - {PX});
  inset-block-start: calc(anchor(--d3-pt center) - {PH}); inset-block-end: calc(100% - {PY} - {PH});
  background: {stroke}; }}""")
    add(L.group('Stroke', 'the two points are symmetric about the box centre, so a background tile centred in the box '
                'and scaled about it keeps the segment as its diagonal: a magic-corner gradient (to top right when '
                'falling, to bottom right when rising; the other tile has a negative size, so none) draws the line '
                'with an even width; a third layer covers the flat case'))
    add(f""".d3.area li:not(:first-child)::before {{ background: {stroke}, color-mix(in srgb, var(--c) 14%, var(--surface));
  clip-path: polygon(-1px calc({PH} - 2px), 0 calc({PH} - 2px), 100% calc(100% - {PH} - 2px), calc(100% + 1px) calc(100% - {PH} - 2px), calc(100% + 1px) 100%, -1px 100%); }}""")
    add(L.group('Scatter', 'a dot per li at (x, y): r 4px with a 2px surface ring; the tooltip on hover'))
    add(f""".d3.scatter li::after {{ content: attr(data-label); white-space: pre; color: transparent;
  inset-inline-start: calc({PX} - 6px); inset-block-start: calc({PY} - 6px); inline-size: 12px; block-size: 12px;
  box-sizing: border-box; border: 2px solid var(--surface); border-radius: 50%;
  background: color-mix(in srgb, var(--c) 80%, transparent) padding-box;
  line-height: 8px; text-indent: 14px; font-weight: 600; }}
.d3.scatter li:hover::after {{ color: var(--ink); background-color: var(--c); z-index: 2;
  text-shadow: 0 0 3px var(--surface), 0 0 3px var(--surface); }}""")

    add(L.section('Pie and donut', 'd3.pie: the list is a flex row of li as wide as their values, so the row is the '
                  'total and each li starts at the sum before it; the i element in each li is a size container stretched from '
                  'the row\'s start to the li\'s start (anchor()) and as tall as the row (anchor-size()), so 100cqw / '
                  '100cqh is its start angle; its ::before is the arc (clip-path: shape()), its ::after the label'))
    a0p, a1p = '(var(--d3-a0) + var(--pad))', 'max(var(--d3-a0) + var(--pad), var(--d3-a1) - var(--pad))'
    am = f'(({a0p} + {a1p}) / 2)'
    R = 'var(--d3-R)'
    def pt(a, r):
        return f'calc(50% + {r} * sin({a} * 1turn)) calc(50% - {r} * cos({a} * 1turn))'
    ri = f'calc({R} * var(--inner))'
    shape = (f'shape(from {pt(a0p, ri)}, line to {pt(a0p, R)}, arc to {pt(am, R)} of {R} cw, '
             f'arc to {pt(a1p, R)} of {R} cw, line to {pt(a1p, ri)}, arc to {pt(am, ri)} of {ri} ccw, '
             f'arc to {pt(a0p, ri)} of {ri} ccw, close)')
    add(f""".d3.pie {{ --inner: 0; --pad: .002; --mt: 10px; --mb: 10px; --ml: 10px; --mr: 10px; }}
.d3.pie.donut {{ --inner: .58; --pad: .003; }}
.d3.pie > ol {{ display: flex; visibility: hidden; }}
.d3.pie li {{ flex: none; inline-size: calc(var(--v) * {U}); block-size: 0; anchor-name: --d3-li; anchor-scope: --d3-li;
  --d3-R: calc(min({PW}, {PH}) / 2); }}
.d3.pie li > i {{ position: absolute; font-style: normal; container-type: size; pointer-events: none;
  inset-inline-start: anchor(--d3-ext left); inset-inline-end: anchor(--d3-li left);
  inset-block-start: 0; block-size: anchor-size(--d3-ext width); }}
.d3.pie li > i::before, .d3.pie li > i::after {{ content: ""; position: absolute; visibility: visible;
  --d3-a0: calc(100cqw / 100cqh); --d3-a1: calc((100cqw + var(--v) * {U}) / 100cqh); }}
.d3.pie li > i::before {{ pointer-events: auto; background: var(--c);
  inset-inline-start: calc(var(--ml) + {PW} / 2 - {R}); inset-block-start: calc(var(--mt) + {PH} / 2 - {R});
  inline-size: calc(2 * {R}); block-size: calc(2 * {R}); clip-path: {shape};
  transition: translate .25s; }}
.d3.pie li:hover > i::before {{ translate: calc(sin({am} * 1turn) * 8px) calc(cos({am} * 1turn) * -8px); }}
.d3.pie li > i::after {{ --rl: calc({R} * (1 + var(--inner)) / 2 + {R} * .12 * (1 - var(--inner)));
  counter-reset: pct calc(round((var(--d3-a1) - var(--d3-a0)) * 100));
  content: var(--d3-label) "\\A" counter(pct) "%"; white-space: pre; text-align: center; line-height: 1.25;
  color: #fff; font-weight: 600; text-shadow: 0 0 3px #0006; translate: -50% -50%;
  font-size: calc(11px * clamp(0, (var(--d3-a1) - var(--d3-a0) - .035) * 400, 1));
  inset-inline-start: calc(var(--ml) + {PW} / 2 + var(--rl) * sin({am} * 1turn));
  inset-block-start: calc(var(--mt) + {PH} / 2 - var(--rl) * cos({am} * 1turn)); }}
.d3.pie li:hover > i::after {{ content: var(--d3-label) "\\A" var(--d3-vs) " · " counter(pct) "%"; font-size: 12px; }}""")
    add(L.group('Slice colours', 'categorical, in order; past eight, other (never a cycled hue)'))
    for i in range(8):
        add(f'.d3:is(.bar, .pie) li:nth-child(8n + {i + 1}) {{ --c: var(--c{i + 1}); }}')
    add('.d3:is(.bar, .pie) li:nth-child(n + 9) { --c: var(--other); }')

    add(L.section('Partition (icicle)', 'd3.partition: nested lists in flex rows; a leaf is as wide as its value, '
                  'a parent as wide as its row of children (the sum), and every row overflows the figure, so '
                  'flex-shrink (proportional to the flex basis) scales all widths by one factor'))
    add(f""".d3.icicle {{ display: block; --unit: 1000px; --band: 34px; --mt: 0px; }}
.d3.icicle ol {{ display: flex; margin: 0; padding: 0; list-style: none; place-self: auto; }}
.d3.icicle li {{ flex: 0 1 auto; min-inline-size: 0; display: flex; flex-direction: column; }}
.d3.icicle li:not(:has(> ol)) {{ inline-size: calc(var(--v) * {U}); }}
.d3.icicle li::before {{ content: var(--d3-label); contain: inline-size; block-size: var(--band); box-sizing: border-box;
  padding: 3px 5px; border: 1px solid var(--surface); background: var(--c, #555); color: #fff; font-weight: 600;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.d3.icicle li li::before {{ background: color-mix(in oklab, var(--c) 78%, #fff); }}
.d3.icicle li li li::before {{ background: color-mix(in oklab, var(--c) 58%, #fff); color: var(--ink); font-weight: 400; }}
.d3.icicle li li li li::before {{ background: color-mix(in oklab, var(--c) 40%, #fff); }}
.d3.icicle li:not(:has(> ol))::before {{ content: var(--d3-label) "\\A" attr(data-v); white-space: pre; line-height: 1.25;
  block-size: auto; flex: 1; }}
.d3.icicle li:hover:not(:has(li:hover))::before {{ outline: 2px solid var(--ink); outline-offset: -2px; overflow: visible; z-index: 1; }}""")
    for i in range(8):
        add(f'.d3.icicle > ol > li > ol > li:nth-child(8n + {i + 1}) {{ --c: var(--c{i + 1}); }}')

    add(L.section('Tree', 'd3.tree + d3.linkVertical: nested lists, each parent centred over its children by flex; a '
                  'link is the child li::before, from its parent link box (the last --d3-l(depth - 1) before it '
                  'in tree order) to its own node, drawn as a cubic curve with clip-path: shape()'))
    K = '100cqw'
    nh = 'var(--node-h)'
    lw = '.75px'
    link = (f'shape(from calc({K} - {lw}) 0, curve to calc(100% - {K} - {lw}) 100% with calc({K} - {lw}) 50% / '
            f'calc(100% - {K} - {lw}) 50%, line to calc(100% - {K} + {lw}) 100%, curve to calc({K} + {lw}) 0 with '
            f'calc(100% - {K} + {lw}) 50% / calc({K} + {lw}) 50%, close)')
    add(f""".d3.tree {{ display: block; --node-h: 20px; --gap: 40px; padding-block-start: var(--mt); }}
.d3.tree ul {{ display: flex; justify-content: center; margin: 0; padding: 0; list-style: none; }}
.d3.tree li {{ display: flex; flex-direction: column; align-items: center; padding: 0 2px; anchor-scope: --d3-node; }}
.d3.tree span {{ anchor-name: --d3-node; block-size: {nh}; line-height: calc({nh} - 2px); box-sizing: border-box;
  padding: 0 7px; border: 1px solid var(--c1); border-radius: 10px; background: var(--surface); color: var(--ink);
  white-space: nowrap; margin-block-end: var(--gap); position: relative; z-index: 1; }}
.d3.tree li:not(:has(> ul)) > span {{ margin-block-end: 0; border-color: transparent; background: none; padding: 0 3px;
  writing-mode: vertical-rl; block-size: auto; inline-size: {nh}; line-height: {nh}; }}
.d3.tree li:not(:has(> ul)) > span::before {{ content: ""; display: inline-block; inline-size: 7px; block-size: 7px;
  border-radius: 50%; background: var(--c1); margin-block-end: 4px; }}
.d3.tree li::before {{ content: ""; position: absolute; pointer-events: none; background: var(--axis);
  inset-block-end: anchor(--d3-node top); inset-inline-end: calc(anchor(--d3-node center) - {K}); clip-path: {link}; }}""")
    sel = '.d3.tree > ul > li'
    for d in range(1, 9):
        if d == 1:
            add(f'{sel}::before {{ anchor-name: --d3-l1; inset-inline-start: calc(anchor(--d3-node center) - {K}); '
                f'inset-block-start: anchor(--d3-node top); background: none; }}')
        else:
            add(f'{sel}::before {{ anchor-name: --d3-l{d}; inset-inline-start: calc(anchor(--d3-l{d - 1} right) - 2 * {K}); '
                f'inset-block-start: calc(anchor(--d3-l{d - 1} bottom) + {nh}); }}')
        sel += ' > ul > li'

    add(L.section('Calendar heatmap', 'd3.scaleSequential on a calendar: the li share one grid cell (their heights are '
                  'the values, so the cell is the max); ::before is the day square, placed by sibling-index(); its '
                  'colour comes from a long ramp gradient slid by the box width, which anchor-size() sets from v / max'))
    G = '20000px'
    ramp = ', '.join(f'{c} calc(var(--cell) + {i / (len(SEQ) - 1):.4f} * {G})' for i, c in enumerate(SEQ))
    f = f'(var(--v) * {U} / {YD})'
    add(f""".d3.calendar {{ --cell: 11px; --cgap: 2px; --start: 0; --ml: 28px; --mt: 22px; --legend: 160px; }}
.d3.calendar > ol {{ display: grid; visibility: hidden; }}
.d3.calendar li {{ grid-area: 1 / 1; inline-size: 0; block-size: calc(var(--v) * {U});
  --i: calc(sibling-index() - 1 + var(--start)); }}
.d3.calendar li::before, .d3.calendar li::after {{ content: ""; position: absolute; visibility: visible; }}
.d3.calendar li::before {{
  inset-inline-start: calc(var(--ml) + round(down, var(--i) / 7, 1) * (var(--cell) + var(--cgap)));
  inset-block-start: calc(var(--mt) + mod(var(--i), 7) * (var(--cell) + var(--cgap)));
  block-size: var(--cell); inline-size: calc({G} * (1 - {f}) + var(--cell));
  background: linear-gradient(to right, {ramp}) right / calc({G} + 2 * var(--cell)) 100% no-repeat;
  clip-path: inset(0 calc(100% - var(--cell)) 0 0 round 2px); }}
.d3.calendar li:hover::after {{ content: attr(data-label) "  " attr(data-v); z-index: 2; color: var(--ink);
  font-weight: 600; white-space: pre; box-sizing: border-box; border: 2px solid var(--ink); border-radius: 3px;
  inline-size: calc(var(--cell) + 4px); block-size: calc(var(--cell) + 4px); line-height: var(--cell);
  text-indent: calc(var(--cell) + 8px); text-shadow: 0 0 3px var(--surface), 0 0 3px var(--surface), 0 0 3px var(--surface);
  inset-inline-start: calc(var(--ml) + round(down, var(--i) / 7, 1) * (var(--cell) + var(--cgap)) - 2px);
  inset-block-start: calc(var(--mt) + mod(var(--i), 7) * (var(--cell) + var(--cgap)) - 2px); }}
.d3.calendar > .axis.y::before, .d3.calendar > .axis.y::after {{ --d3-L: calc(var(--legend) * var(--d3-step) / var(--d3-top)); }}
.d3.calendar > .axis.y::after {{ z-index: 0; inset-inline-start: var(--ml); inline-size: var(--legend); block-size: 8px;
  inset-block-start: calc(var(--mt) + 7 * (var(--cell) + var(--cgap)) + 12px); border-radius: 2px;
  background: linear-gradient(to right, {', '.join(SEQ)}); }}
.d3.calendar > .axis.y::before {{ content: {tick_content(range(MAXTICKS))};
  inset-inline-start: calc(var(--ml) - var(--d3-L) / 2); inline-size: calc((var(--d3-nt) + 1) * var(--d3-L));
  inset-block-start: calc(var(--mt) + 7 * (var(--cell) + var(--cgap)) + 22px); block-size: 1.3em; text-align: center;
  columns: calc(var(--d3-nt) + 1); column-gap: 0; column-fill: auto; display: block; line-height: 1.3em; }}""")
    return '\n'.join(out) + '\n'


# --------------------------------------------------------------------------------------------------------------------
# The gallery
# --------------------------------------------------------------------------------------------------------------------
def esc(s):
    return html.escape(s, quote=False)


def page(css_text):
    rnd = random.Random(7)
    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    bar_v = [12, 19, 7, 23, 16, 30, 26]
    bar_v2 = [21, 9, 15, 11, 28, 6, 17]
    bars = '\n'.join(f'    <li data-v="{a}" data-v2="{b}" data-label="{d}"></li>' for d, a, b in zip(days, bar_v, bar_v2))
    bar = f"""<input type="checkbox" class="d3-v2" id="bar-v2"><label for="bar-v2">next week</label>
<input type="checkbox" class="d3-sort" id="bar-sort"><label for="bar-sort">sort</label>
<figure class="d3 bar">
  <div class="axis y"></div>
  <ol>
{bars}
  </ol>
</figure>"""
    s1, s2 = [], []
    a, b = 40.0, 22.0
    for i in range(24):
        a = max(2, a + rnd.uniform(-9, 10)); b = max(2, b + rnd.uniform(-6, 7))
        s1.append(round(a, 1)); s2.append(round(b, 1))
    ol = lambda s, name: (f'  <ol data-label="{name}">\n' + '\n'.join(f'    <li data-v="{v}" data-label="{i:02}:00"></li>' for i, v in enumerate(s)) + '\n  </ol>')
    line = f"""<figure class="d3 line">
  <div class="axis y"></div>
{ol(s1, 'north')}
{ol(s2, 'south')}
</figure>"""
    area = f"""<figure class="d3 area dots" style="--ticks: 4">
  <div class="axis y"></div>
{ol([round(v * 1234) for v in s1], 'visits')}
</figure>"""
    pts = []
    for i in range(60):
        x = rnd.uniform(0.5, 9.5); y = 0.6 * x + rnd.gauss(0, 1.1) + 1
        pts.append(f'    <li data-x="{x:.2f}" data-v="{max(0.1, y):.2f}" data-label="#{i}  ({x:.1f}, {max(0.1, y):.1f})"></li>')
    scatter = """<figure class="d3 scatter" style="--ml: 36px">
  <div class="axis y"></div>
  <div class="axis x"></div>
  <ol>
""" + '\n'.join(pts) + """
  </ol>
</figure>"""
    fruit = [('Apples', 42), ('Pears', 23), ('Plums', 17), ('Figs', 11), ('Kiwis', 8), ('Limes', 5)]
    lis = '\n'.join(f'    <li data-v="{v}" data-label="{n}"><i></i></li>' for n, v in fruit)
    pie = f"""<figure class="d3 pie" style="--height: 280px">
  <ol>
{lis}
  </ol>
</figure>"""
    donut = pie.replace('d3 pie"', 'd3 pie donut"')
    tree_data = ('flare', [('analytics', [('cluster', [('Agglomerative', 3), ('Community', 4), ('Hierarchical', 6)]),
                                          ('graph', [('Betweenness', 3), ('LinkDistance', 6), ('MaxFlow', 2), ('ShortestPaths', 6)]),
                                          ('optimization', [('AspectRatio', 7)])]),
                           ('animate', [('Easing', 17), ('FunctionSequence', 6), ('interpolate', [('ArrayInterp', 2), ('ColorInterp', 3), ('DateInterp', 2)]),
                                        ('Transition', 10), ('Tween', 6)]),
                           ('data', [('converters', [('Converters', 7), ('JSONConverter', 3)]), ('DataField', 2), ('DataSchema', 2), ('DataSet', 1)]),
                           ('display', [('DirtySprite', 8), ('LineSprite', 2), ('RectSprite', 3), ('TextSprite', 10)])])

    def nest(node, ind, leafv):
        name, kids = node
        pad = '  ' * ind
        if isinstance(kids, list):
            inner = '\n'.join(nest(k, ind + 2, leafv) for k in kids)
            return leafv(name, None, pad, inner)
        return leafv(name, kids, pad, None)

    def ice(name, v, pad, inner):
        if inner is None:
            return f'{pad}<li data-v="{v}" data-label="{name}"></li>'
        return f'{pad}<li data-label="{name}">\n{pad}  <ol>\n{inner}\n{pad}  </ol>\n{pad}</li>'

    def tre(name, v, pad, inner):
        if inner is None:
            return f'{pad}<li><span>{name}</span></li>'
        return f'{pad}<li><span>{name}</span>\n{pad}  <ul>\n{inner}\n{pad}  </ul>\n{pad}</li>'
    icicle = f"""<figure class="d3 icicle" style="--height: 180px">
  <ol>
{nest(tree_data, 2, ice)}
  </ol>
</figure>"""
    small = ('flare', [tree_data[1][0], tree_data[1][2]])
    tree = f"""<figure class="d3 tree" style="--height: 330px">
  <ul>
{nest(small, 2, tre)}
  </ul>
</figure>"""
    import datetime
    d0 = datetime.date(2026, 1, 1)
    cal = []
    for i in range(365):
        d = d0 + datetime.timedelta(i)
        v = max(0, round(6 + 5 * math.sin(i / 58) + (4 if d.weekday() < 5 else -3) + rnd.gauss(0, 2.4), 1))
        cal.append(f'    <li data-v="{v}" data-label="{d.isoformat()}"></li>')
    calendar = f"""<figure class="d3 calendar" style="--height: 150px; --start: {(d0.weekday() + 1) % 7}">
  <div class="axis y"></div>
  <ol>
""" + '\n'.join(cal) + """
  </ol>
</figure>"""
    demos = [('Bar chart', 'scaleBand · scaleLinear().nice() · axisLeft · transition', bar),
             ('Line chart', 'two series sharing one extent; hover for the crosshair', line),
             ('Area chart', 'values in the thousands: ticks in k', area),
             ('Scatter plot', 'data-x and data-v, two nice axes', scatter),
             ('Pie', 'd3.pie: each slice starts at the running total, measured by layout', pie),
             ('Donut', 'd3.arc innerRadius: the same list with class donut', donut),
             ('Partition', 'd3.partition (icicle): parents are as wide as the sum of their leaves', icicle),
             ('Tree', 'd3.tree with curved links (d3.linkVertical)', tree),
             ('Calendar', 'd3.scaleSequential: 365 days, colour from v / nice max', calendar)]
    secs = []
    for title, sub, code in demos:
        secs.append(f"""<section>
<h2>{title}</h2><p class="sub">{sub}</p>
{code}
<details><summary>markup</summary><pre>{esc(code)}</pre></details>
</section>""")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>d3.css: charts in pure CSS</title>
<link rel="stylesheet" href="d3.css">
<style>
body {{ font: 15px/1.5 system-ui, sans-serif; color: #191919; max-width: 900px; margin: 0 auto; padding: 24px; }}
h1 {{ font-size: 28px; margin: 0 }} h2 {{ font-size: 18px; margin: 32px 0 0 }} .sub {{ color: #666; margin: 0 0 8px }}
section > label {{ font-size: 13px; margin-right: 12px; }}
details pre {{ font-size: 12px; background: #f6f6f6; padding: 8px; overflow: auto; max-height: 300px; }}
</style></head><body>
<h1>d3.css</h1>
<p>Data-driven charts with no JavaScript: the data is in HTML attributes, and the stylesheet measures it, picks nice
domains, scales, draws ticks, axes, lines and layouts.</p>
{''.join(secs)}
</body></html>
"""


def main():
    text = L.check(css(), 'd3-css/build.py')
    with open(os.path.join(HERE, 'd3.css'), 'w') as f:
        f.write(text)
    with open(os.path.join(HERE, 'index.html'), 'w') as f:
        f.write(page(text))
    print(f'd3.css {len(text)} bytes, index.html')


if __name__ == '__main__':
    main()
