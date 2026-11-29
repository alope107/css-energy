#!/usr/bin/env python3
"""Build riftlab.css: python3 src/build.py out/riftlab.html (one page, its CSS inline; ~1.5 MB).

gen.py writes the engine (CSS + markup) as JSON; this wraps it with page.html and ui.css, fills their placeholders
from the engine's constants and adds the pointer grid. PLAIN=1 adds a <!--BODYINFO …--> comment for the tools.
"""
import base64, json, os, subprocess, sys, tempfile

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
kf = os.path.join(os.path.dirname(tmp), 'keys.woff')        # the key font (keyfont.py), inlined
subprocess.run([sys.executable, os.path.join(HERE, 'keyfont.py'), kf], check=True)
C = e['consts']
VW, VH = C['VW'], C['VH']
CELL = 10                   # pointer grid: columns of cells, 10 view px each
GC, GR = VW // CELL, VH // CELL
# the weapon bar's tiles (ui.css .bar, view px): the grid cells whose centres lie in one carry its class (q0 q1 q2 qr)
TILES = [('q0', 307, 417), ('q1', 425, 535), ('q2', 543, 653), ('qr', 661, 741)]
# on a touch screen the bar is at the top, taller (ui.css): those cells are .qt with the same tile classes
TOUCHBAR = (8, 56)
def cell(c, r):
    x, y = c * CELL + CELL / 2, r * CELL + CELL / 2
    for k, x0, x1 in TILES:
        if x0 <= x <= x1 and 492 <= y <= 526:
            return f'<i class="q {k}"></i>'
        if x0 <= x <= x1 and TOUCHBAR[0] <= y <= TOUCHBAR[1]:
            return f'<i class="qt {k}"></i>'
    return '<i></i>'
# the build stamp, shown on the page (top right): the commit, + when css-fps has uncommitted changes, the build time
def _git(*a):
    r = subprocess.run(['git', '-C', HERE, *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ''
import time
BUILD = f"build {_git('rev-parse', '--short', 'HEAD') or '?'}{'+' if _git('status', '--porcelain', '--', '..') else ''} {time.strftime('%Y-%m-%d %H:%M:%S %Z')}"
MX, MY = 290, 196           # the gun's muzzle (gen.py MUZZLE): the gun is drawn so its emitter's centre is there
rep = {
    '<!--ENGINE_HTML-->': e['html'],
    '<!--BUILD-->': BUILD,
    '<!--GRID-->': ''.join('<b>' + ''.join(cell(c, r) for r in range(GR)) + '</b>' for c in range(GC)),
    '__KEYFONT__': base64.b64encode(open(kf, 'rb').read()).decode(), '__KBW__': '1000', '__HVW__': f'{VW / 2:g}', '__HVH__': f'{VH / 2:g}', '__VW__': str(VW), '__VH__': str(VH),
    '__HS__': str(C['HS']), '__PERSP__': C['PERSP'], '__GRAV__': C['GRAV'],
    '__2WX__': str(2 * C['WX']), '__2WZ__': str(2 * C['WZ']), '__WX__': str(C['WX']), '__WZ__': str(C['WZ']), '__CEIL__': str(C['CEIL']),
    '__PW__': C['PW'], '__PH__': C['PH'],
    '__PADP__': str(C['PADP']), '__PADB__': str(C['PADB']), '__PADW__': str(5 * C['PADP']), '__PADBW__': str(3 * C['PADB']),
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
# write beside it and rename into place: a server answering mid-build would send a truncated page under the old
# Content-Length (behind ngrok's HTTP/2 the phone got ERR_HTTP2_PROTOCOL_ERROR and a white page)
open(dst + '.tmp', 'w').write(page)
os.replace(dst + '.tmp', dst)
print(f'{dst}: {len(page) / 1e6:.1f} MB ({BUILD})', file=sys.stderr)
