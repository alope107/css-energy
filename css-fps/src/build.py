#!/usr/bin/env python3
"""Build { Cascade }: python3 src/build.py out/cascade.html (one page, its CSS inline; ~1.5 MB).

gen.py writes the engine (CSS + markup) as JSON; this wraps it with page.html and ui.css, fills their placeholders
from the engine's constants and adds the pointer grid, the CC0 textures (__TEX_<name>__), the rim's SVGs and the
ripple's displacement map. PLAIN=1 adds a <!--BODYINFO …--> comment for the tools.
"""
import base64, json, math, os, re, shutil, struct, subprocess, sys, tempfile, urllib.parse, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'shared', 'py'))
import csslabel as lbl
sys.path.insert(0, os.path.join(HERE, '..', '..', 'css-physics', 'src'))
import rigid3d             # css-physics's solver module: here its shared page CSS (rigid3d.css)
import fx3d               # css-physics's image helpers (PNG, JPEG data: URIs)
sys.path.insert(0, HERE)
import bake                # the static faces' baked lighting (the platforms' shadows, ambient occlusion)
import sticks              # the touch sticks' HTML and CSS
import ffcompat            # Firefox: a fallback after every rule with an if() (Chrome drops them: false @supports)

dst = sys.argv[1] if len(sys.argv) > 1 else 'cascade.html'
tmp = os.path.join(tempfile.mkdtemp(), 'engine.json')
r = subprocess.run([sys.executable, os.path.join(HERE, 'gen.py'), tmp], capture_output=True, text=True)
if r.returncode:
    sys.exit(r.stderr)
sys.stderr.write(r.stderr.strip().splitlines()[-1] + '\n')
e = json.load(open(tmp))
C = e['consts']
VW, VH = C['VW'], C['VH']
CELL = 10                   # pointer grid: columns of cells, 10 view px each
GC, GR = VW // CELL, VH // CELL
TILES = [('qr', 661, 741)]     # (the gun tiles q0-q2 at 307-653 were buttons too, until the bar only showed the gun)
# on a touch screen the bar is at the top, taller (ui.css), and its tiles are buttons (sticks.py): their places, view px
TOUCHTILES = {'q0': (307, 417, 8, 56), 'q1': (425, 535, 8, 56), 'q2': (543, 653, 8, 56), 'qr': (661, 741, 8, 56)}
# the cursor (ui.css): a crosshair, and an arrow the way the view turns in the turning zones' outer band (AX, AY view px:
# where turning is fast); the zones themselves (gen.py ZX, ZY) reach in to a dead zone of 160 x 100 px
AX, AY = 120, 70
def cell(c, r):
    x, y = c * CELL + CELL / 2, r * CELL + CELL / 2
    for k, x0, x1 in TILES:
        if x0 <= x <= x1 and 492 <= y <= 526:
            return f'<i class="q {k}"></i>'
    z = (['zl'] if x < AX else ['zr'] if x > VW - AX else []) + (['zt'] if y < AY else ['zb'] if y > VH - AY else [])
    return f'<i class="{" ".join(z)}"></i>' if z else '<i></i>'
# the build stamp, shown on the page (top right): the commit, + when css-fps has uncommitted changes, the build time
def _git(*a):
    r = subprocess.run(['git', '-C', HERE, *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ''
import time
BUILD = f"build {_git('rev-parse', '--short', 'HEAD') or '?'}{'+' if _git('status', '--porcelain', '--', '..') else ''} {time.strftime('%Y-%m-%d %H:%M:%S %Z')}"
# the gun wheel (ui.css .gw): GWSLOTS snapped slots of GWS px, three a period of --gw; it starts at the middle one
GWS, GWSLOTS = 120, 600
# (.ext: the wheel's whole extent from its first layout, .mid: the start, slot GWSLOTS / 2, a multiple of 3; both before
# the slots, which the parser can stop partway through: ui.css)
GUNSLOTS = '<b class="ext"></b><b class="mid"></b>' + '<i class="sl"></i>' * GWSLOTS
MX, MY = 290, 196           # the gun's muzzle (gen.py MUZZLE): the gun is drawn so its emitter's centre is there
def favicon_uri():
    svg = open(os.path.join(HERE, '..', 'cascade-logo', 'favicon.svg')).read().strip()
    return 'data:image/svg+xml,' + urllib.parse.quote(svg, safe=' /=:.,-')


# lcss.html's parts (split at its <!--part:…--> comments; the first, its notes, dropped): the checkbox before #app,
# the start screen in the arena, the box after #app
LCSS = dict(re.findall(r'<!--part:([\w-]+)-->\n(.*?)(?=<!--part:|\Z)', open(os.path.join(HERE, 'lcss.html')).read(), re.S)) \
    if e.get('rtb') else {'before-app': '', 'arena': '', 'after-app': ''}
LCSS = {k: v.strip() for k, v in LCSS.items()}
rep = {
    '<!--ENGINE_HTML-->': e['html'], '<!--GUNSLOTS-->': GUNSLOTS,
    '<!--BUILD-->': BUILD,
    # the tab's icon: the logo's two portals (../cascade-logo/favicon.svg, written by its src/story.py)
    '__FAVICON__': favicon_uri(),
    # the level CSS box and the start screen (lcss.html's parts, lcss.css): the playtest page's only (RTB: its blocks
    # come from a pasted #INI too)
    '<!--LCSS-->': LCSS['after-app'],
    # (#app's :has() tests, anchored by child combinators from #app down to the grid: an unanchored :has() searches the
    # whole of #app, the scene included, whenever an element with such a rule restyles)
    '__GW__': '>.stage>.fit>.arena>.gw', '__GR__': '>.stage>.fit>.arena>.gw>.gr',
    '<!--GRID-->': ''.join('<b>' + ''.join(cell(c, r) for r in range(GR)) + '</b>' for c in range(GC)),
    '__SCR2__': str(C['SCR'] // 2), '__SCRF2__': str(C['SCR_FF'] // 2), '__SCRF__': str(C['SCR_FF']), '__SROWSF__': str(C['SROWS_FF']), '__WKNF__': str(C['SCR_FF'] // C['WKP_FF']), '__SCR__': str(C['SCR']), '__SROWS__': str(C['SROWS']), '__WKN__': str(C['SCR'] // C['WKP']),
    '__WKP__': str(C['WKP']), '__GWS__': str(GWS), '__GWMID__': str(GWS * (GWSLOTS // 2)), '__GWEXT__': str(GWS * GWSLOTS), '__GWN__': str(GWSLOTS // 3), '__HVW__': f'{VW / 2:g}', '__HVH__': f'{VH / 2:g}', '__VW__': str(VW), '__VH__': str(VH),
    '__HS__': str(C['HS']), '__PERSP__': C['PERSP'], '__GRAV__': C['GRAV'],
    '__2WX__': str(2 * C['WX']), '__2WZ__': str(2 * C['WZ']), '__WX__': str(C['WX']), '__WZ__': str(C['WZ']), '__CEIL__': str(C['CEIL']),
    '__PW__': C['PW'], '__DSS__': os.environ.get('DSS', '3'), '__PH__': C['PH'],
    # (the touch controls, sticks.py: what says which fingers are down, before #app; the view's and the tiles', in the gun
    # wheel's scroller; the sticks and buttons, after #app)
    '<!--LATCHES-->': sticks.latches(), '<!--TOUCHVIEW-->': sticks.view_html(), '<!--STICKS-->': sticks.html(),
    '__TSCOPE__': ','.join(sticks.SCOPE), 
    '__TVIEW__': sticks.view_read(VW, ('', 'wkk', 'scroll(root block)', C['SCR'] // C['WKP']), ('', 'gwk', '--gwt', GWSLOTS // 3)),
    '__GUNL__': f'{VW / 2 + MX - 48:g}', '__GUNT__': f'{VH / 2 + MY - 66:g}',
    '__AX__': str(AX), '__AY__': str(AY),
}
# CC0 textures (../css-physics/textures/SOURCES.md; the files are its derived/, from derive.js): __TEX_<name>__ in ui.css
# is that JPEG as a data: URI. Each appears in one rule without var(), parsed once.
TEXD = os.path.join(HERE, '..', '..', 'css-physics', 'textures', 'derived')
def tex(m):
    return fx3d.jpg_uri(os.path.join(TEXD, m.group(1) + '-color.jpg'))
# the ripple's displacement map (page.html #warp): R, G = 0.5 + the radial direction times a wave packet around 0.72 of
# the radius (a ring that pushes outward, then inward); B unused
def ripmap(n=192):
    rows = []
    for y in range(n):
        row = bytearray([0])
        for x in range(n):
            dx, dy = (x + .5) / n * 2 - 1, (y + .5) / n * 2 - 1
            r = math.hypot(dx, dy)
            p = math.sin((r - .72) / .3 * math.pi * 1.5) * math.exp(-((r - .72) / .15) ** 2) if 1e-3 < r < 1 else 0
            ux, uy = (dx / r, dy / r) if r > 1e-3 else (0, 0)
            row += bytes([round(127.5 + 127 * ux * p), round(127.5 + 127 * uy * p), 128])
        rows.append(bytes(row))
    return 'data:image/png;base64,' + base64.b64encode(fx3d.png(n, n, b''.join(rows))).decode()
# the rim (ui.css .rim), per portal colour, drawn on a circle at the window's edge (1/RIMB of the radius): a soft glow,
# arcs (a blurred stroke under a pale core), sparks (short bright dashes) and the crisp edge
RIMB = 1.3
def svg_uri(u):
    return '"data:image/svg+xml,' + u.replace('%', '%25').replace('#', '%23').replace('<', '%3C').replace('>', '%3E') + '"'
def ring(r, col, w, dash='', blur=0, op=1, rot=0):
    d = f" stroke-dasharray='{dash}' transform='rotate({rot} 100 100)'" if dash else ''
    return (f"<circle cx='100' cy='100' r='{r:.2f}' fill='none' stroke='{col}' stroke-width='{w}' opacity='{op}'{d}"
            + (f" filter='url(#b{blur})'" if blur else '') + '/>')
def blurs(*ss):
    return ''.join(f"<filter id='b{b}' x='-30%' y='-30%' width='160%' height='160%'><feGaussianBlur stdDeviation='{b}'/></filter>" for b in ss)
R = 100 / RIMB
ARCS = '44 40 12 52 60 34 18 64'
SPARKS = '11 40 5 58 14 31 6 74 9 47 4 64'
for P, col, mid, core in (('A', '#19d3c5', '#8ff5ea', '#f2fffd'), ('B', '#ff4fa3', '#ffa8d2', '#fff6fa')):
    rep[f'__RIM_{P}__'] = svg_uri("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 200'>" + blurs(5, 3, 1.5) +
                                  ring(R, col, 11, blur=5, op=.35) + ring(R, col, 12, ARCS, 3) + ring(R, col, 6.5, ARCS) +
                                  ring(R, mid, 3.4, ARCS) + ring(R, core, 1.6, ARCS) +
                                  ring(R + 2, col, 4.5, SPARKS, 1.5, rot=40) + ring(R + 2, core, 2, SPARKS, rot=40) +
                                  ring(R, col, 2.2) + ring(R, '#fff', .8, op=.85) + '</svg>')
# the closed portal (ui.css .fill, "the lid"), per colour, on a circle that is the window's edge: two sets of spiral
# arms that turn at different speeds, each arm a glow with a pale core. Nothing is drawn within LHOLE of the centre: the
# lid opens by scaling up until that hole is wider than the window. Bitmaps, not SVG like the rim: their tiles are
# rasterized on every shot, and as blurred SVG paths they took 0.5 s of raster work each time (2026-12-22). One index
# image per set, one palette per colour (a level of light: its colour and alpha).
LHOLE = 0.07
def lidmap(n, turn, glow, core, lo, hi, size=256, levels=64):
    """n arms winding `turn` rad from radius lo to hi (even in log r), their glow and core this wide (rad): rows of levels"""
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            dx, dy = (x + .5) / size * 2 - 1, (y + .5) / size * 2 - 1
            r = math.hypot(dx, dy)
            if not lo < r < hi:
                row.append(0); continue
            u = math.log(r / lo) / math.log(hi / lo)
            d = ((math.atan2(dy, dx) - turn * u) * n / (2 * math.pi) + .5) % 1 - .5     # (from the nearest arm, in arms)
            d *= 2 * math.pi / n
            fade = min(1, u / .12, (1 - u) / .1)
            row.append(round((levels - 1) * fade * min(1, .55 * math.exp(-(d / glow) ** 2) + .45 * math.exp(-(d / core) ** 2))))
        rows.append(bytes(row))
    return size, levels, b''.join(rows)
def palpng(size, raw, pal):
    """an indexed PNG: raw its rows (a filter byte, then an index per pixel), pal its colours (r, g, b, a), 0-255"""
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 3, 0, 0, 0)) +
        ch(b'PLTE', bytes(v for c in pal for v in c[:3])) + ch(b'tRNS', bytes(c[3] for c in pal)) + ch(b'IDAT', zlib.compress(raw, 9)) + ch(b'IEND', b'')).decode()
rgb = lambda c: [int(c[k:k + 2], 16) for k in (1, 3, 5)]
def lidpng(m, col, pale, op):
    size, levels, raw = m
    a, b = rgb(col), rgb(pale)
    pal = []
    for v in range(levels):
        u = v / (levels - 1); w = max(0, (u - .5) / .5)
        pal.append([round(a[k] + (b[k] - a[k]) * w) for k in range(3)] + [round(255 * op * min(1, u * 1.5))])
    return palpng(size, raw, pal)
def oklab(c):
    r, g, b = ((v / 255 / 12.92) if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4 for v in c)
    l, m, s = (v ** (1 / 3) for v in (.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b, .0883024619 * r + .2817188376 * g + .6299787005 * b))
    return (.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s)
def unoklab(L, a, b):
    l, m, s = (v ** 3 for v in (L + .3963377774 * a + .2158037573 * b, L - .1055613458 * a - .0638541728 * b, L - .0894841775 * a - 1.291485548 * b))
    lin = (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s)
    return [round(255 * min(1, max(0, 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))) for v in lin]
def liddisc(col, size=256):
    """what the arms turn over: rings of the portal's colour, from pale at the hole through near black to the edge, as
    radial-gradient() in oklab drew it (but that was most of the lid's raster, on every shot): an index per radius, a colour per index"""
    mix = lambda to, w: tuple(p + (q - p) * w for p, q in zip(oklab(rgb(col)), oklab(to)))     # (color-mix(in oklab))
    W, K = (255, 255, 255), (0, 0, 0)
    stops = [(LHOLE + .013, mix(W, .6)), (.105, mix(K, 0)), (.17, mix(K, .7)), (.34, mix(K, .9)), (.72, mix(K, .78)), (1, mix(K, .3))]
    pal = []
    for i in range(256):
        r = i / 255
        k = next((k for k in range(1, len(stops)) if r <= stops[k][0]), len(stops) - 1)
        (r0, c0), (r1, c1) = stops[k - 1], stops[k]; u = min(1, max(0, (r - r0) / (r1 - r0)))
        pal.append(unoklab(*(p + (q - p) * u for p, q in zip(c0, c1))) + [round(255 * min(1, max(0, (r - LHOLE) / .013)))])
    raw = b''.join(bytes([0] + [min(255, round(255 * math.hypot((x + .5) / size * 2 - 1, (y + .5) / size * 2 - 1))) for x in range(size)]) for y in range(size))
    return palpng(size, raw, pal)
_l1, _l2 = lidmap(5, 3.6, .3, .1, .1, .98), lidmap(7, 4.6, .12, .03, .09, .95)
for P, col, mid, core in (('A', '#19d3c5', '#8ff5ea', '#f2fffd'), ('B', '#ff4fa3', '#ffa8d2', '#fff6fa')):
    rep[f'__LID1_{P}__'], rep[f'__LID2_{P}__'] = lidpng(_l1, col, mid, .75), lidpng(_l2, col, core, .95)
    rep[f'__LID0_{P}__'] = liddisc(col)
rep['__LHOLE__'] = str(LHOLE)
rep['__LSC__'] = f'{1.04 / LHOLE:.2f}'      # (the lid's scale once open: the hole just past the window's edge)
rep['__LSS__'] = '2'
rep['__RIMB__'] = str(RIMB)
rep['__RSS__'] = '3'
rep['__RIPMAP__'] = ripmap()
rep['__RIPAMP__'] = '170'
ui = rigid3d.expand_css(open(os.path.join(HERE, 'ui.css')).read())   # (with css-physics's rigid3d.css blocks)
for mark, text in (('/*sticks: props*/', sticks.props()), ('/*sticks: rules*/', sticks.css(VW, VH, TOUCHTILES))):
    assert ui.count(mark) == 1, mark
    ui = ui.replace(mark, text)
page = open(os.path.join(HERE, 'page.html')).read()
# (the balls' materials, ui.css .mt<k>: only those the level's balls use, each texture is ~15 KB)
ui = re.sub(r'\.mt(\d)\{[^}]*\}\.mt\1>\.q\{[^}]*\}\n', lambda m: m.group(0) if f'tx mt{m.group(1)}"' in e['html'] else '', ui)
ui = re.sub(r'__TEX_(\w+)__', tex, ui)
# the static faces' tiles (textures/tiles.js: each face's look as one repeating image): __TILE_<name>__
ui = re.sub(r'__TILE_(\w+)__', lambda m: fx3d.jpg_uri(os.path.join(HERE, '..', 'textures', m.group(1) + '.jpg')), ui)
css = ui + '\n' + (open(os.path.join(HERE, 'lcss.css')).read() if e.get('rtb') else '') + e['css']
# SHOW=1 (show.py): the presentation page, css-physics's demo turning into the game; its CSS last, so it wins
SHOW = os.environ.get('SHOW') == '1'
if e.get('rtb'):
    page = page.replace('<button id="app"', LCSS['before-app'] + '\n<button id="app"', 1)
    assert LCSS['arena'] and page.count('<p class="nosda">') == 1
    page = page.replace('<p class="nosda">', LCSS['arena'] + '\n    <p class="nosda">', 1)
if SHOW:
    import show
    sh = show.build(C, e['plats'], e['drawn'], C['WX'], C['WZ'], C['CEIL'], rep['__GR__'], rep['__GW__'])
    rep['<!--ENGINE_HTML-->'] = e['html'].replace('<div class="cam">', '<div class="cam">' + sh['cam'], 1)
    assert rep['<!--ENGINE_HTML-->'] != e['html']
    page = page.replace('<button id="app"', sh['checkbox'] + '\n<button id="app"', 1).replace('<div class="gw">', '<div class="gw">' + sh['goset'], 1)
    assert page.count('</head>') == 1
    page = page.replace('</head>', sh['head'] + '\n</head>', 1)
    page = page.replace('<title>Cascade</title>', '<title>trans.css</title>\n<meta name="claude:search" content="'
                        'A pure-CSS physics demo with no JavaScript: boxes and balls in a 3D tray you can click and drag, seen from above. '
                        'A button plays a slow cinematic transition: the tray grows into a room, the camera swoops down into first person, the walls and platforms rise, '
                        'pushing the bodies around, and textures sweep in, ending in a playable first-person physics sandbox with portals.">')
    assert '<title>trans.css</title>' in page, 'page.html: the show replaces its <title>Cascade</title>'
# baked lighting (bake.py): each static face's lightmap, a dark PNG whose alpha is the light lost, drawn over the face
# as its border image (fill, no slices: the whole box). BAKE=0 leaves it out (to compare).
if os.environ.get('BAKE') != '0':
    # (a level's cache is committed beside it; test geometry (gen.py XGEOM) caches beside the page instead)
    lv = e['level']
    cache = (os.path.join(os.path.dirname(os.path.abspath(dst)), f"{lv['name']}.test.baked.css") if lv['test']
             else bake.cache_for(lv['path']))
    # (RTB, the playtest page: the blocks move, so only the room is baked, without their shadows)
    lm = bake.lightmaps([] if e.get('rtb') else e['plats'], C['WX'], C['WZ'], C['CEIL'], [] if e.get('rtb') else e['drawn'], cache)
    css += '\n' + lbl.section('Baked lighting', 'bake.py: the platforms\' shadows and ambient occlusion on the static faces') + '\n'
    css += '.wl,.pq{border-image-slice:0 fill;border-image-width:0}\n'
    css += ''.join(f'{sel}{{border-image-source:url({u})}}\n' for sel, u in sorted(lm.items()))
if SHOW:
    css += '\n' + lbl.section('Show', 'show.py: css-physics\'s demo turning into the game on a click') + '\n' + sh['css']
for a, b in rep.items():
    css, page = css.replace(a, b), page.replace(a, b)
css = ffcompat.add(css)
css = lbl.check(lbl.header('css-fps/src/build.py (page, ui.css) and gen.py (engine)', 'css-fps/docs/ARCHITECTURE.md') + '\n' + css, dst)
# A var() with no fallback of a property nothing declares or registers is invalid, and its declaration silently does
# nothing: the generator dropped or renamed what it reads (a constant folded away while a rule read it by name: the
# rift shot's P?d and P?g in levels with no portal block, which no body could cross).
_bare = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
_known = set(re.findall(r'(--[\w-]+)\s*:', _bare + page)) | set(re.findall(r'@property\s+(--[\w-]+)', _bare))
_lost = sorted(set(re.findall(r'var\(\s*(--[\w-]+)\s*\)', _bare)) - _known)
if _lost:
    sys.exit(f'build.py: var() of properties nothing declares: {", ".join(_lost[:12])}{" …" if len(_lost) > 12 else ""}')
page = page.replace('<!--CSS-->', '<style>\n' + css + '\n</style>')
if os.environ.get('PLAIN') == '1':
    page = page.replace('</body>', '<!--BODYINFO ' + json.dumps(dict(bodies=e['bodyinfo'], regs=e['regs'], consts=C, plats=e['plats'], drawn=e['drawn'])) + '-->\n</body>')
os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
# write beside it and rename into place: a server answering mid-build would send a truncated page under the old
# Content-Length (behind ngrok's HTTP/2 the phone got ERR_HTTP2_PROTOCOL_ERROR and a white page)
open(dst + '.tmp', 'w').write(page)
os.replace(dst + '.tmp', dst)
# the show's files beside the page (the song: music/<name>.<hash>.opus), and none of its older ones
if SHOW:
    _md = os.path.join(os.path.dirname(os.path.abspath(dst)), 'music')
    os.makedirs(_md, exist_ok=True)
    for _n, _src in sh['files'].items():
        _to = os.path.join(os.path.dirname(os.path.abspath(dst)), _n)
        assert os.path.dirname(_to) == _md, _n
        if not os.path.exists(_to):
            shutil.copyfile(_src, _to + '.tmp')
            os.replace(_to + '.tmp', _to)
    for _old in set(os.listdir(_md)) - {os.path.basename(_n) for _n in sh['files']}:
        os.remove(os.path.join(_md, _old))
print(f'{dst}: {len(page) / 1e6:.1f} MB ({BUILD})', file=sys.stderr)
