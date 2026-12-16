"""rover_preview.py out.html: the rover (src/rover.py) alone, big, from several angles, poses and guns (a still page
for looking at the model: no engine; each view sets the yaw, pitch, heading and velocity the engine would)."""
import os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import rover as R

html, faces = R.build()
REGS = [('YT', '', 0, 1), ('YP', '', 0, 1), ('PT', '', 0, 1), ('VX0', '', 0, 1), ('VZ0', '', 0, 1)]
RIDX = {n: i for i, (n, *_r) in enumerate(REGS)}
css = R.render_css(RIDX, REGS, R.f)
css = re.sub(r'animation-name:[^;]*;animation-timeline:[^;]*;', '', css, count=1)
reg = "".join(f"@property --{p}{{syntax:'<number>';inherits:false;initial-value:0}}" for p in ('yo', 'yp', 'cpt'))
reg += "@property --wpr{syntax:'<integer>';inherits:true;initial-value:0}"
# views: (camera yaw deg, camera tilt deg, rover yaw rad, pitch rad, heading rad (cos/sin), vx, vz, wpr)
V = [(30, -18, 0, -0.1, 0, 0, 0, 0), (150, -15, 0.0, 0.25, 0, 0, 0, 1), (-70, -25, 0.9, -0.3, 0, 0, -380, 2),
     (90, -5, 0, 0, 0, 380, 0, 0), (0, -60, 0.6, 0, 0, 0, 0, 1), (200, -12, -0.7, 0.2, 0.3, 0, 0, 2)]
cells = []
for k, (cy, ct, yo, pt, hd, vx, vz, wp) in enumerate(V):
    st = f'--yo:{yo};--yp:0;--cpt:{pt};--rvx:{vx};--rvz:{vz}'
    rv = html.replace('class="rg rov"', f'class="rg rov" style="{st}"', 1)
    cells.append(f'<div class="cell" style="--wpr:{wp}"><div class="scn" style="transform:translateZ(-60px) rotateX({ct}deg) rotateY({cy}deg) scale(3.2)">'
                 f'<div class="flo"></div>{rv}</div><span>view {cy}/{ct} yaw {yo} pitch {pt} v {vx},{vz}</span></div>')
page = f"""<!DOCTYPE html><meta charset="utf-8"><title>rover</title><style>
:root{{--ta:#19d3c5;--tb:#ff4fa3;--tg:#ffd166}}
body{{margin:0;background:#2a2d31;display:grid;grid-template-columns:repeat(3,420px);gap:4px;font:12px monospace;color:#aaa}}
.cell{{position:relative;width:420px;height:340px;perspective:700px;overflow:hidden;background:linear-gradient(#5a6068,#3a3e44)}}
.cell span{{position:absolute;left:6px;bottom:4px}}
.scn{{position:absolute;left:50%;top:62%;transform-style:preserve-3d}}
.flo{{position:absolute;left:-60px;top:-60px;width:120px;height:120px;transform:translateY(22px) rotateX(90deg);
  background:repeating-linear-gradient(0deg,#555b63 0 1px,transparent 1px 20px),repeating-linear-gradient(90deg,#555b63 0 1px,#41464d 1px 20px)}}
{reg}{css}{faces}
</style>{''.join(cells)}"""
open(sys.argv[1], 'w').write(page)
