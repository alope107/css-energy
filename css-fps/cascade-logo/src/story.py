"""{ Cascade }, the story: the blue portal opens and the word bursts out of it, sways to rest; the pink portal opens;
the word winds up and goes round once (into the pink, out of the blue); the blue portal closes; the word winds up and
leaves through the pink one, which closes after it. Then a beat of nothing, and again.
Braces: the game's portal colours (css-fps/src/build.py rims). Word: Unbounded ExtraBold (SIL OFL,
@fontsource/unbounded), outlined to paths.

The word is drawn twice, the second copy L to the right (L: the portals' distance apart plus TUNNEL, the stretch of the
trip spent in neither), clipped to the space between the portals: what goes into the pink one is the copy that comes
out of the blue one. Every move is keyframes of one offset (MOVES); each letter follows them a little after the one
before it, its own lag added at the starts and stops (it leans back as it sets off, pitches forward when it stops)."""
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(HERE, '..')

FONT = os.path.join(HERE, '..', 'font', 'unbounded-latin-800-normal.woff')
W, H = 1000, 340
SIZE = 98
TEXT = 'Cascade'
STAGGER = 0.012                           # s between letters
BLUE = ('#19d3c5', '#8ff5ea', '#f2fffd')  # build.py: portal A (colour, mid, core)
PINK = ('#ff4fa3', '#ffa8d2', '#fff6fa')  # portal B

f = TTFont(FONT)
gs, cmap, hmtx, upm = f.getGlyphSet(), f.getBestCmap(), f['hmtx'], f['head'].unitsPerEm
s = SIZE / upm
track = -0.02 * SIZE
names = [cmap[ord(c)] for c in TEXT]
tw = sum(hmtx[n][0] for n in names) * s + track * (len(names) - 1)
cap = f['OS/2'].sCapHeight * s
x0, base = (W - tw) / 2, H / 2 + cap / 2
fmt = lambda v: f'{v:.1f}'.rstrip('0').rstrip('.')
glyphs, x = [], x0
for n in names:
    pen, bp = SVGPathPen(gs, ntos=fmt), BoundsPen(gs)
    gs[n].draw(TransformPen(pen, (s, 0, 0, -s, x, base)))
    gs[n].draw(TransformPen(bp, (s, 0, 0, -s, x, base)))
    glyphs.append((pen.getCommands(), bp.bounds))
    x += hmtx[n][0] * s + track

GAP = 84                                  # word to a brace's spine
BH, BW = 122, 36                          # a brace's half height, the reach of its point
lx, rx = x0 - GAP, x0 + tw + GAP          # the spines: the portals, where the word is cut
D = rx - lx
TUNNEL = 340
L = D + TUNNEL
SLANT = 40                                # px a leaning letter's top can reach past its box
P_IN = rx - x0 + SLANT                    # the word just out of sight past the blue portal
P_OUT = -L - (x0 + tw - lx) - SLANT       # the second copy just out of sight past the pink one

# ---- the moves: (time s, offset px, skewX deg, scaleX, lag px (times the letter's place, 0 front .. 1 back),
# easing to the next key). The lag: the back of the word trails as it sets off, runs into the front as it stops.
EASE, IN, OUT, LIN = 'ease-in-out', 'cubic-bezier(.55,0,.85,.35)', 'cubic-bezier(.15,.6,.35,1)', 'linear'
WHOOSH = 'cubic-bezier(.6,0,1,.6)'


def settle(t, p):
    """overshoot past p, pitched forward, and sway to rest"""
    return [(t, p - 18, 14, .95, -16, EASE), (t + .27, p + 7, -7, 1.02, 6, EASE), (t + .54, p - 2, 3.5, .99, -2, EASE),
            (t + .81, p, -1.5, 1, 0, EASE), (t + 1.08, p, .6, 1, 0, EASE), (t + 1.35, p, 0, 1, 0, LIN)]


def go_round(t, p):
    """from rest at p: wind up, off, round through the portals, settle at p - L"""
    return [(t, p, 0, 1, 0, EASE), (t + .43, p + 18, 7, .96, -6, IN), (t + .75, p - .12 * L, -17, 1.07, 30, LIN),
            (t + 1.24, p - .86 * L, -10, 1.09, 12, OUT)] + settle(t + 1.51, p - L)


KEYS = (
    [(0, P_IN, -14, 1.08, 26, LIN),                   # waiting in the blue portal, already moving
     (.42, P_IN, -14, 1.08, 26, OUT)]                 # out it comes, braking
    + settle(1.0, 0)
    + go_round(3.0, 0)
    + [(6.35, -L, 0, 1, 0, EASE), (6.78, -L + 18, 7, .96, -6, WHOOSH),   # wind up, and away through the pink portal
       (7.3, P_OUT, -18, 1.1, 34, LIN), (7.301, P_IN, -14, 1.08, 26, LIN)]
)
T = 9.0                                   # s, the whole story; the last stretch is empty
OPEN, SHUT = {'blue': (0.0, 5.3), 'pink': (2.0, 7.55)}, .45   # s each portal starts opening, closing; how long


def pct(t):
    return f'{100 * t / T:.3f}'.rstrip('0').rstrip('.') + '%'


def letter_keyframes(i):
    r = i / (len(TEXT) - 1)
    body = ''.join(f'{pct(t)}{{transform:translateX({p + lag * r:.1f}px) skewX({sk}deg) scaleX({sc});'
                   f'animation-timing-function:{e}}}' for t, p, sk, sc, lag, e in KEYS)
    end = KEYS[-1]
    body += f'100%{{transform:translateX({end[1] + end[4] * r:.1f}px) skewX({end[2]}deg) scaleX({end[3]})}}'
    return f'@keyframes go{i}{{{body}}}'


# ---- when the word crosses a portal (its flare): simulate the offset (CSS easings, linear enough for this) ----
def bez(x1, y1, x2, y2):
    def fn(x):
        lo, hi = 0.0, 1.0
        for _ in range(40):
            t = (lo + hi) / 2
            if 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t ** 2 * x2 + t ** 3 < x:
                lo = t
            else:
                hi = t
        t = (lo + hi) / 2
        return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t ** 2 * y2 + t ** 3
    return fn
EF = {EASE: bez(.42, 0, .58, 1), IN: bez(.55, 0, .85, .35), OUT: bez(.15, .6, .35, 1), LIN: lambda u: u,
      WHOOSH: bez(.6, 0, 1, .6)}


def offset(t):
    for (t0, p0, *_, e), (t1, p1, *_r) in zip(KEYS, KEYS[1:]):
        if t0 <= t <= t1:
            return p0 + (p1 - p0) * EF[e]((t - t0) / (t1 - t0))
    return KEYS[-1][1]


def crossings(spine):
    """time spans in which some of the word is at the spine (either copy)"""
    spans, on = [], None
    for k in range(int(T * 200)):
        t = k / 200
        p = offset(t)
        hit = any(x0 + c + p - 10 < spine < x0 + tw + c + p + 10 for c in (0, L))
        if hit and on is None:
            on = t
        if not hit and on is not None:
            spans.append((on, t))
            on = None
    return spans


def flare_keyframes(name, spans, opening):
    keys = [(0, 0)]
    for a in opening:                                        # a flash as it opens
        keys += [(a, 0), (a + .25, .6), (a + .6, 0)]
    for a, b in spans:
        keys += [(a - .05, 0), (a + .08, .55), (b, .4), (b + .25, 0)]
    keys = sorted(keys) + [(T, 0)]
    return f'@keyframes {name}{{' + ''.join(f'{pct(t)}{{opacity:{o}}}' for t, o in keys) + '}'


# a portal opens from its point: each arm of the brace is drawn out from the point to its end (stroke-dashoffset over
# pathLength 100), speeding up and slowing down; it closes back into the point. Hidden in between (opacity: else the
# round caps would leave a dot at the point). The dashes are set in the keyframes only: a renderer that doesn't animate
# (and reduced motion) draws the whole brace, where one that ignores pathLength would cut it 100 px along.
INOUT = 'cubic-bezier(.65,0,.35,1)'


def portal_keyframes(name, t_open, t_shut):
    k = [(0, 100, 0, LIN), (t_open, 100, 1, INOUT), (t_open + SHUT, 0, 1, LIN), (t_shut, 0, 1, INOUT),
         (t_shut + SHUT, 100, 1, LIN), (t_shut + SHUT + .01, 100, 0, LIN), (T, 100, 0, LIN)]
    body = ''.join(f'{pct(t)}{{stroke-dasharray:100 101;stroke-dashoffset:{o};opacity:{v};animation-timing-function:{e}}}'
                   for t, o, v, e in k)
    return f'@keyframes {name}{{{body}}}.{name} path{{animation:{name} {T}s infinite}}'


def brace(cx, flip):
    """two arms, each from the point to its end"""
    h, w = BH, BW
    arm = lambda sy: (f'M {-w} 0 C {-w * .35} {sy * 2} 0 {sy * 16} 0 {sy * 40} L 0 {sy * (h - 40)} '
                      f'C 0 {sy * (h - 10)} {w * .1} {sy * h} {w} {sy * h}')
    t = f'translate({cx:.1f} {H / 2}) scale({-1 if flip else 1} 1)'
    return ''.join(f'<path d="{arm(sy)}" transform="{t}" pathLength="100"/>' for sy in (-1, 1))


def portal(cx, flip, cols, name):
    col, mid, core = cols
    b = brace(cx, flip)
    return f'''<g class="{name}" fill="none" stroke-linecap="round" stroke-linejoin="round">
    <g stroke="{col}" opacity=".5" stroke-width="46" filter="url(#b12)">{b}</g>
    <g class="fl{name}" stroke="{col}" stroke-width="64" filter="url(#b18)">{b}</g>
    <g stroke="{col}" stroke-width="30" filter="url(#b4)">{b}</g>
    <g stroke="{col}" stroke-width="22">{b}</g>
    <g stroke="{mid}" stroke-width="11">{b}</g>
    <g stroke="{core}" stroke-width="4.5">{b}</g>
  </g>'''


def svg(bg):
    ink = '#f3f5f9' if bg else '#0b0d12'
    back = (f'<rect width="{W}" height="{H}" rx="28" fill="#0b0d12"/>'
            f'<rect width="{W}" height="{H}" rx="28" fill="url(#vig)"/>') if bg else ''
    letters = []
    for lag, fill, op in ((.032, 'url(#trail)', .2), (.016, 'url(#trail)', .35), (0, ink, 1)):
        for i, (d, _) in enumerate(glyphs):
            for off in (0, L):
                letters.append(f'<g transform="translate({off:.1f} 0)"><path class="l" style="animation-name:go{i};'
                               f'animation-delay:{i * STAGGER + lag:.3f}s" fill="{fill}" opacity="{op}" d="{d}"/></g>')
    css = [letter_keyframes(i) for i in range(len(TEXT))]
    css.append(portal_keyframes('pb', *OPEN['blue']))
    css.append(portal_keyframes('pp', *OPEN['pink']))
    for name, spine, op in (('flpb', rx, OPEN['blue'][0]), ('flpp', lx, OPEN['pink'][0])):
        css.append(flare_keyframes(name, crossings(spine), [op]))
        css.append(f'.{name}{{opacity:0;animation:{name} {T}s linear infinite}}')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <title>{{ Cascade }}</title>
  <style>
    .l{{transform-box:fill-box;transform-origin:50% 100%;animation-duration:{T}s;animation-iteration-count:infinite;animation-fill-mode:backwards}}
    {''.join(css)}
    @media (prefers-reduced-motion:reduce){{.l,.pb path,.pp path,.flpb,.flpp{{animation:none}}.l{{transform:none}}}}
  </style>
  <defs>
    <filter id="b18" x="-150%" y="-40%" width="400%" height="180%"><feGaussianBlur stdDeviation="18"/></filter>
    <filter id="b12" x="-150%" y="-40%" width="400%" height="180%"><feGaussianBlur stdDeviation="12"/></filter>
    <filter id="b4" x="-100%" y="-30%" width="300%" height="160%"><feGaussianBlur stdDeviation="4"/></filter>
    <radialGradient id="vig" cx=".5" cy=".5" r=".7"><stop offset="0" stop-color="#1a1f2b"/><stop offset="1" stop-color="#0b0d12" stop-opacity="0"/></radialGradient>
    <linearGradient id="trail" x1="0" x2="1"><stop offset="0" stop-color="{PINK[0]}"/><stop offset="1" stop-color="{BLUE[0]}"/></linearGradient>
    <clipPath id="between"><rect x="{lx:.1f}" y="0" width="{D:.1f}" height="{H}"/></clipPath>
  </defs>
  {back}
  <g clip-path="url(#between)">
    {''.join(letters)}
  </g>
  {portal(lx, False, PINK, 'pp')}
  {portal(rx, True, BLUE, 'pb')}
</svg>
'''


# the favicon: the two portals alone, pink { and blue }, at rest: the logo's braces scaled into a 64-unit box, their
# strokes thicker for their size (a tab shows it at 16 px), a faint glow that fades out inside the box; no background,
# no animation. Each brace is one <path> (both arms), drawn four times by <use>.
FAV = 64
FK = 25 / BH                              # the scale: a brace's half height 25
FX = 15.5                                 # the spines' distance from the middle
FLAYERS = ((0, 10, 1.4), (0, 8.5, 0), (1, 4.2, 0), (2, 1.6, 0))   # (colour index, stroke width, glow blur) per layer


def favicon():
    arms = brace(0, False).replace(f' transform="translate(0.0 {H / 2}) scale(1 1)" pathLength="100"/>', '')
    d = ' '.join(re.findall(r'd="([^"]+)"', arms))
    defs = [f'<path id="br" d="{d}"/>', '<filter id="g" x="-1" y="-.5" width="3" height="2">'
            f'<feGaussianBlur stdDeviation="{FLAYERS[0][2] / FK:.1f}"/></filter>']
    out = []
    for cx, flip, cols in ((FAV / 2 - FX, False, PINK), (FAV / 2 + FX, True, BLUE)):
        out.append(f'<g transform="translate({cx:g} {FAV / 2:g}) scale({-FK if flip else FK:.4f} {FK:.4f})">')
        for k, sw, blur in FLAYERS:
            out.append(f'<use href="#br" stroke="{cols[k]}" stroke-width="{sw / FK:.0f}"'
                       + (' opacity=".5" filter="url(#g)"' if blur else '') + '/>')
        out.append('</g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {FAV} {FAV}"><title>{{ Cascade }}</title>'
            f'<defs>{"".join(defs)}</defs><g fill="none" stroke-linecap="round" stroke-linejoin="round">'
            + ''.join(out) + '</g></svg>\n')


open(os.path.join(DEST, 'favicon.svg'), 'w').write(favicon())
open(os.path.join(DEST, 'cascade-logo.svg'), 'w').write(svg(True))
open(os.path.join(DEST, 'cascade-logo-transparent.svg'), 'w').write(svg(False))
print('wrote cascade-logo.svg, cascade-logo-transparent.svg, favicon.svg')
