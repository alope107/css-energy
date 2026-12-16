#!/usr/bin/env python3
"""holotop.py out.html: the slice hologram (src/props.py holo_slices) seen from straight above, one cell (the stack's
slices are horizontal: from above they are the hologram, a ring). atlas.js screenshots it into
textures/props/holo_top.png (saved as .webp, quality 90); props.py's holo() shows it on a horizontal plane when the eye looks down (or up) on it.
Harness page."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'src'))
os.environ['HOLO_ATLAS'] = '1'
import props, level
LV = level.load(os.path.join(HERE, '..', '..', 'levels', 'lab.json'))
C = dict(WX=LV.WX, WZ=LV.WZ, CEIL=LV.CEIL, PLATS=LV.PLATS)
d = props.holo_slices(C)
W, PX = props.HOLO_TOP, 1.5
w = round(W * PX)
inner = d['atlas'].replace('class="pg hst"', 'class="pg hst" style="animation:none"')
# (the stack's centre at the cell's centre, turned so its top faces the camera: rotateX(-90deg) brings -y (up) to +z)
cell = (f'<div class="cell"><div class="pg" style="transform:translate({w / 2}px,{w / 2}px) scale3d({PX},{PX},{PX}) '
        f'rotateX(-90deg) translateY({-props.HOLO_CY}px)">{inner}</div></div>')
page = (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}'
        f'.cell{{position:absolute;left:0;top:0;width:{w}px;height:{w}px;perspective:{40 * w}px;overflow:hidden}}'
        f'{props.BASE_CSS}{d["css"]}.hsl{{animation:none!important;opacity:.95}}.mq,.hcone{{display:none}}</style></head><body>{cell}</body></html>')
page = re.sub(r'__PROP_([\w.]+)__', lambda m: props.uri(m.group(1)), page)
open(sys.argv[1], 'w').write(page)
print(sys.argv[1], w, w)
