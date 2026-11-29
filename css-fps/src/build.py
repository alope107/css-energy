#!/usr/bin/env python3
"""Build riftlab.css: python3 src/build.py out/riftlab.html (one page, its CSS inline; ~1.5 MB).

gen.py writes the engine (CSS + markup) as JSON; this wraps it with page.html and ui.css, fills their placeholders
from the engine's constants and adds the pointer grid. PLAIN=1 adds a <!--BODYINFO …--> comment for the tools.
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'shared', 'py'))
import csslabel as lbl
sys.path.insert(0, os.path.join(HERE, '..', '..', 'css-physics', 'src'))
import rigid3d             # css-physics's solver module: here its shared page CSS (rigid3d.css)

dst = sys.argv[1] if len(sys.argv) > 1 else 'riftlab.html'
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
# the weapon bar's tiles (ui.css .bar, view px): the grid cells whose centres lie in one carry its class (q0 q1 q2 qr)
TILES = [('q0', 307, 417), ('q1', 425, 535), ('q2', 543, 653), ('qr', 661, 741)]
ZX, ZY = C['ZX'], C['ZY']    # the turning zones (gen.py): their cells get a class each for the cursor (ui.css)
def cell(c, r):
    x, y = c * CELL + CELL / 2, r * CELL + CELL / 2
    for k, x0, x1 in TILES:
        if x0 <= x <= x1 and 492 <= y <= 526:
            return f'<i class="q {k}"></i>'
    z = (['zl'] if x < ZX else ['zr'] if x > VW - ZX else []) + (['zt'] if y < ZY else ['zb'] if y > VH - ZY else [])
    return f'<i class="{" ".join(z)}"></i>' if z else '<i></i>'
# the gun wheel (ui.css .gw): GWSLOTS snapped slots of GWS px, three a period of --gw; it starts at the middle one
GWS, GWSLOTS = 120, 600
GUNSLOTS = '<b class="mid"></b>' + '<i class="sl"></i>' * GWSLOTS        # (.mid: the start, slot GWSLOTS / 2, a multiple of 3)
MX, MY = 290, 196           # the gun's muzzle (gen.py MUZZLE): the gun is drawn so its emitter's centre is there
rep = {
    '<!--ENGINE_HTML-->': e['html'], '<!--GUNSLOTS-->': GUNSLOTS,
    '<!--GRID-->': ''.join('<b>' + ''.join(cell(c, r) for r in range(GR)) + '</b>' for c in range(GC)),
    '__SCR2__': str(C['SCR'] // 2), '__SCR__': str(C['SCR']), '__SROWS__': str(C['SROWS']), '__WKN__': str(C['SCR'] // C['WKP']),
    '__WKP__': str(C['WKP']), '__GWS__': str(GWS), '__GWMID__': str(GWS * (GWSLOTS // 2)), '__GWN__': str(GWSLOTS // 3), '__HVW__': f'{VW / 2:g}', '__HVH__': f'{VH / 2:g}', '__VW__': str(VW), '__VH__': str(VH),
    '__HS__': str(C['HS']), '__PERSP__': C['PERSP'], '__GRAV__': C['GRAV'],
    '__2WX__': str(2 * C['WX']), '__2WZ__': str(2 * C['WZ']), '__WX__': str(C['WX']), '__WZ__': str(C['WZ']), '__CEIL__': str(C['CEIL']),
    '__PW__': C['PW'], '__PH__': C['PH'],
    '__GUNL__': f'{VW / 2 + MX - 48:g}', '__GUNT__': f'{VH / 2 + MY - 66:g}',
}
ui = rigid3d.expand_css(open(os.path.join(HERE, 'ui.css')).read())   # (with css-physics's rigid3d.css blocks)
page = open(os.path.join(HERE, 'page.html')).read()
css = ui + '\n' + e['css']
for a, b in rep.items():
    css, page = css.replace(a, b), page.replace(a, b)
css = lbl.check(lbl.header('css-fps/src/build.py (page, ui.css) and gen.py (engine)', 'css-fps/docs/ARCHITECTURE.md') + '\n' + css, dst)
page = page.replace('<!--CSS-->', '<style>\n' + css + '\n</style>')
if os.environ.get('PLAIN') == '1':
    page = page.replace('</body>', '<!--BODYINFO ' + json.dumps(dict(bodies=e['bodyinfo'], regs=e['regs'], consts=C, plats=e['plats'])) + '-->\n</body>')
os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
open(dst, 'w').write(page)
print(f'{dst}: {len(page) / 1e6:.1f} MB', file=sys.stderr)
