#!/usr/bin/env python3
"""meshbench.py mode n out.html: a torus knot of ~n faces as CSS (src/mesh.py, mode homog|border|grad), orbited by a
main-thread property animation (as the game moves its camera: style, and re-raster of painted layers). Harness page:
experiments/visuals/meshbench.js times it. No script in the page."""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))
import mesh as M
mode, n, dst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
seg = 8 if n < 400 else 12
rings = max(8, n // seg)
polys = M.tube(M.torus_knot(2, 3, 120, 45), rings, seg, 26)
if mode in ('border', 'grad'):
    pass
cols = ['#e07a5f', '#3d9be9', '#81b29a', '#f2cc8f']
mesh = [(p, cols[(i // seg) % 4]) for i, p in enumerate(polys)]
fs = M.faces(mesh, 'border' if mode == 'border' else 'homog')
css, html = [], []
for i, (m, c, k) in enumerate(fs):
    mm = ','.join(M.fmt(v) for v in m)
    if k == 'q':
        bg = f'background:{c}' if mode != 'grad' else f'background:linear-gradient({c},{c} 60%,#000)'
        css.append(f'.f{i}{{{bg};transform:matrix3d({mm})}}')
    else:
        css.append(f'.f{i}{{border-color:{c} transparent transparent transparent;transform:matrix3d({mm})}}')
    html.append(f'<i class="{ "q" if k == "q" else "t"} f{i}"></i>')
page = f'''<!doctype html><html><head><meta charset="utf-8"><style>
@property --a{{syntax:'<number>';inherits:false;initial-value:0}}
body{{margin:0;background:#111;overflow:hidden}}
.v{{position:fixed;inset:0;perspective:700px;perspective-origin:50% 50%}}
.c{{position:absolute;left:50%;top:50%;transform-style:preserve-3d;animation:orb 8s linear infinite;
  transform:translateZ(calc(-150px - 120px * sin(var(--a) * 2deg))) rotateX(-20deg) rotateY(calc(var(--a) * 1deg))}}
@keyframes orb{{to{{--a:360}}}}
.c i{{position:absolute;left:0;top:0;transform-origin:0 0;backface-visibility:hidden}}
.q{{width:{M.S}px;height:{M.S}px}}
.t{{width:0;height:0;border-style:solid;border-width:{M.S}px {M.S}px 0 0}}
{''.join(css)}
{os.environ.get('XCSS','')}
</style></head><body><div class="v"><div class="c">{''.join(html)}</div></div></body></html>'''
open(dst, 'w').write(page)
print(dst, len(fs), 'faces')
