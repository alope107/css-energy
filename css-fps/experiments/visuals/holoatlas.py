#!/usr/bin/env python3
"""holoatlas.py out.html: the slice hologram (src/props.py holo_slices) at HOLO_N turns, seen from a little below (as
from the floor), one turn a cell, stacked: atlas.js screenshots it into textures/props/holo_turn.webp. Harness page."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src'))
os.environ['HOLO_ATLAS'] = '1'
import props, level
LV = level.load(os.path.join(HERE, '..', '..', 'levels', 'lab.json'))
C = dict(WX=LV.WX, WZ=LV.WZ, CEIL=LV.CEIL, PLATS=LV.PLATS)
d = props.holo_slices(C)
N, W, H, PX = props.HOLO_N, props.HOLO_W, props.HOLO_H, 1.5
w, h = round(W * PX), round(H * PX)
inner = d['atlas'].replace('class="pg hst"', 'class="pg hst" style="animation:none;transform:rotateY(var(--a))"')
cells = ''.join(f'<div class="cell" style="top:{k * h}px;--a:{360 * k / N}deg"><div class="pg" style="transform:translate({w / 2}px,{h - 12 * PX}px) scale3d({PX},{PX},{PX}) rotateX(14deg)">{inner}</div></div>' for k in range(N))
page = (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}'
        f'.cell{{position:absolute;left:0;width:{w}px;height:{h}px;perspective:{4 * h}px;perspective-origin:50% 75%;overflow:hidden}}'
        f'{props.BASE_CSS}{d["css"]}.hsl{{animation:none!important;opacity:.95}}.mq{{display:none}}</style></head><body>{cells}</body></html>')
page = re.sub(r'__PROP_([\w.]+)__', lambda m: props.uri(m.group(1)), page)
open(sys.argv[1], 'w').write(page)
print(sys.argv[1], w, N * h)
