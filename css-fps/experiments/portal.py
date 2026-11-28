# static prototype: FPS camera in a room, portal A on the left wall shows the view out of portal B on the back wall
WX, WZ, CEIL = 600, 600, 320
P = 600  # perspective (view px)
VW, VH = 960, 540
PW, PH = 45, 70
def walls():
    # (class, width, height, transform placing a plane facing into the room)
    return [
      ('w1', 2*WX, 2*WZ, f'translate3d(0,0,0) rotateX(90deg)', '#3a3f4a'),         # floor y=0
      ('w2', 2*WX, 2*WZ, f'translate3d(0,{-CEIL}px,0) rotateX(-90deg)', '#262a31'),  # ceiling
      ('w3', 2*WZ, CEIL, f'translate3d({-WX}px,{-CEIL/2}px,0) rotateY(90deg)', '#55606e'),   # left x=-WX
      ('w4', 2*WZ, CEIL, f'translate3d({WX}px,{-CEIL/2}px,0) rotateY(-90deg)', '#4d5866'),   # right
      ('w5', 2*WX, CEIL, f'translate3d(0,{-CEIL/2}px,{-WZ}px)', '#5d6878'),                # back z=-WZ
      ('w6', 2*WX, CEIL, f'translate3d(0,{-CEIL/2}px,{WZ}px) rotateY(180deg)', '#465160'),  # front
    ]
boxes = [(-200, -40, -300, 40, '#e9a23b'), (150, -30, -100, 30, '#d1495b'), (-400, -50, 300, 50, '#66a182'), (400,-25,400,25,'#7b6cf6')]
def scene(cls):
    h = [f'<div class="{cls} sc">']
    for c, w, hh, t, col in walls():
        h.append(f'<i class="pl {c}" style="width:{w}px;height:{hh}px;margin:{-hh/2}px 0 0 {-w/2}px;transform:{t};--c:{col}"></i>')
    for x, y, z, r, col in boxes:
        fs = [f'translateZ({r}px)', f'rotateY(180deg) translateZ({r}px)', f'rotateY(90deg) translateZ({r}px)', f'rotateY(-90deg) translateZ({r}px)', f'rotateX(90deg) translateZ({r}px)', f'rotateX(-90deg) translateZ({r}px)']
        h.append(f'<div class="bx" style="transform:translate3d({x}px,{y}px,{z}px)">' + ''.join(f'<i style="width:{2*r}px;height:{2*r}px;margin:{-r}px 0 0 {-r}px;transform:{t};background:color-mix(in oklab,{col},#000 {k*9}%)"></i>' for k, t in enumerate(fs)) + '</div>')
    h.append('</div>')
    return ''.join(h)
# portal frames: t x b = n, n into the room. A on the left wall (n=+x), B on the back wall (n=+z)
A = dict(c=(-WX+0.5, -110, -150), t=(0, 0, -1), b=(0, 1, 0), n=(1, 0, 0))
B = dict(c=(200, -110, -WZ+0.5), t=(1, 0, 0), b=(0, 1, 0), n=(0, 0, 1))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
for Q in (A, B): assert cross(Q['t'], Q['b']) == Q['n']
def win(S, D, cls):
    # S's frame on the wall; inside, the scene seen out of D. CSS computes the eye-relative values.
    t, b, n, c = S['t'], S['b'], S['n'], S['c']
    m = ','.join(map(str, [*t, 0, *b, 0, *n, 0, *c, 1]))
    rel = lambda v: f'(({" + ".join(f"(var(--e{a}) - {c[i]}) * {v[i]}" for i, a in enumerate("xyz"))}))'
    tD, bD, nD, cD = D['t'], D['b'], D['n'], D['c']
    cols = []
    for j in range(3):
        cols += [-tD[j], bD[j], -nD[j], 0]
    # translation = -M cD + (PW, PH, 0)
    Mc = [sum(-tD[j]*cD[j] for j in range(3)), sum(bD[j]*cD[j] for j in range(3)), sum(-nD[j]*cD[j] for j in range(3))]
    cols += [-Mc[0] + PW, -Mc[1] + PH, -Mc[2], 1]
    return (f'<div class="pt {cls}" style="transform:matrix3d({m})"><div class="win" style="'
            f'perspective:calc(max(1, {rel(n)}) * 1px);perspective-origin:calc(({rel(t)} + {PW}) * 1px) calc(({rel(b)} + {PH}) * 1px)">'
            f'<div class="vc" style="transform:matrix3d({",".join(map(str, cols))})">{scene("copy")}</div></div></div>')
html = f'''<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#000}}
.view{{position:relative;width:{VW}px;height:{VH}px;overflow:hidden;perspective:{P}px;--ex:var(--x0);--ey:-90;--ez:var(--z0);--yaw:var(--y0)}}
.cam{{position:absolute;left:50%;top:50%;transform-style:preserve-3d;
  transform:translateZ({P}px) rotateX(-6deg) rotateY(calc(var(--yaw) * 1rad)) translate3d(calc(var(--ex) * -1px),calc(var(--ey) * -1px),calc(var(--ez) * -1px))}}
.cam *, .vc *{{transform-style:preserve-3d}}
.sc{{position:absolute;left:0;top:0}}
.sc > *, .bx > *{{position:absolute;left:0;top:0;display:block}}
.pl{{background:linear-gradient(rgb(255 255 255/.08) 1px,transparent 1px) 0 0/40px 40px,linear-gradient(90deg,rgb(255 255 255/.08) 1px,transparent 1px) 0 0/40px 40px,var(--c);backface-visibility:hidden}}
.pt{{position:absolute;left:0;top:0;width:0;height:0}}
.win{{position:absolute;width:{2*PW}px;height:{2*PH}px;left:{-PW}px;top:{-PH}px;overflow:hidden;border-radius:50%;transform-style:flat;
  box-shadow:0 0 0 4px var(--pc),0 0 18px 6px var(--pc);background:#000}}
.vc{{position:absolute;left:0;top:0;width:0;height:0;transform-origin:0 0}}
.A{{--pc:#2de2e6}} .B{{--pc:#ff3ea5}}
.copy .w3.hA, .A .copy .w5, .B .copy .w3{{display:none}}
</style></head><body><div class="view" style="--x0:SX;--z0:SZ;--y0:SY"><div class="cam">{scene("main")}{win(A, B, "A")}{win(B, A, "B")}</div></div></body></html>'''
import sys
for name, (x, z, y) in {'p1': (0, 300, -0.6), 'p2': (-300, 0, -1.2), 'p3': (100, 200, 0.1)}.items():
    open(f'{name}.html', 'w').write(html.replace('SX', str(x)).replace('SZ', str(z)).replace('SY', str(y)))
