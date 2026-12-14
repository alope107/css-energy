#!/usr/bin/env python3
"""atlas.py out.html [cell px] [dirs] [frames]: the robot (src/robot.py) posed in a grid for its sprite atlas: column
= walk frame, row = view direction d (the eye at d * 360/dirs degrees around the robot, from its front towards its +x
side). atlas.js screenshots it with a transparent background into textures/props/robot.png. Harness page (no script)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))
import props, robot, mesh as M
dst = sys.argv[1]
cell = int(sys.argv[2]) if len(sys.argv) > 2 else 128
dirs = int(sys.argv[3]) if len(sys.argv) > 3 else 8
frames = int(sys.argv[4]) if len(sys.argv) > 4 else 8
SC = cell / 100          # model px -> atlas px (the robot is ~86 tall: ~0.86 of a cell)
css, cells = [props.BASE_CSS.split('*/', 1)[1]], []
for d in range(dirs):
    for f in range(frames):
        h, c, n = robot.posed_html_css(f'a{d}_{f}x', props.Faces, f / frames)
        css.append(c)
        th = 360 * d / dirs
        cells.append(f'<div class="cell" style="left:{f * cell}px;top:{d * cell}px"><div class="props" style="transform:translate({cell / 2}px,{cell * 0.93}px) scale3d({SC},{SC},{SC}) rotateX(-8deg) rotateY({-th}deg)">{h}</div></div>')
page = f'''<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;background:transparent}}
.cell{{position:absolute;width:{cell}px;height:{cell}px;perspective:2400px;perspective-origin:50% 60%}}
{''.join(css)}
</style></head><body>{''.join(cells)}</body></html>'''
open(dst, 'w').write(page)
print(dst, frames * cell, 'x', dirs * cell)
