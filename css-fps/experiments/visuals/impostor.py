#!/usr/bin/env python3
"""impostor.py name out.html: a Lod prop (src/props.py) from 8 directions for its impostor atlas: row d is the prop
seen from d * 45 degrees (the eye at angle atan2(dx, dz) around it, 0 = its +z side). impostor.js screenshots it with
a transparent background into textures/props/imp_<name>.webp. Harness page (no script)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src'))
import props, level
name, dst = sys.argv[1], sys.argv[2]
LV = level.load(os.path.join(HERE, '..', '..', 'levels', 'lab.json'))
C = dict(WX=LV.WX, WZ=LV.WZ, CEIL=LV.CEIL, PLATS=LV.PLATS)
d = props.PROPS[name](C)['lod']
PX = float(os.environ.get('PX', 1.6))          # atlas px per world px
W, H = round(2 * d['r'] * PX), round(d['h'] * PX)
cells = []
for k in range(8):
    cells.append(f'<div class="cell" style="top:{k * H}px"><div class="pg" style="transform:translate({W / 2}px,{H}px) scale3d({PX},{PX},{PX}) rotateY({-45 * k}deg)">{d["mesh"]}</div></div>')
css = re.sub if False else None
import re
base = props.BASE_CSS
page = (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}'
        f'.cell{{position:absolute;left:0;width:{W}px;height:{H}px;perspective:{8 * H}px;perspective-origin:50% 55%;overflow:hidden}}'
        f'{base}{d["css"]}</style></head><body>{"".join(cells)}</body></html>')
page = re.sub(r'__PROP_([\w.]+)__', lambda m: props.uri(m.group(1)), page)
open(dst, 'w').write(page)
print(dst, W, 8 * H)
