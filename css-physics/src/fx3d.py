#!/usr/bin/env python3
"""SVG filter effects for the art styles (art3d.py): per-pixel work that the compositor runs, on the GPU where there is one.

Four techniques, each used by one or more styles:

- Deferred lighting (`deferred`): a filter on each box face and sphere disc computes diffuse light from two lights and a
  specular lobe per pixel, from a normal map (an feImage: fixed-width bevels for faces, a hemisphere for discs) and
  light vectors the style engine computes each frame. A filter can't read a custom property, so the vectors travel as
  pixel colours: the element paints its albedo and the two light directions (encoded 0.5 + 0.5 * v per channel) in
  4 px blocks at a known spot and the half vector as its background colour, and the filter cuts a 2 x 2 sample out of
  each (feOffset with a subregion) and tiles it over the whole element (feTile). Every step stores 8 bits per channel,
  so the specular is not pow(n.h, p), whose slope turns the quantisation of n.h into a visible grid, but a Gaussian of
  n - h, one table per channel (feComponentTransfer) multiplied together: the difference keeps its precision. The half
  vector is the background colour, not a gradient block, because Skia dithers gradients by one level, which the
  specular would magnify. (feComposite arithmetic applies k1-k4 to alpha too: every step keeps alpha at 1.)
- Projected shadows (`shadow_css`): each body's hidden .ps copy (gen3d.py) is sheared along the light and flattened
  onto the floor by a filter (blur) on its floor-plane wrapper: the exact silhouette of the tumbling box, softer the
  higher the body.
- Refraction (`glass_*`): backdrop-filter: url() with feDisplacementMap reads what is behind a sphere or a face and
  bends it (a ball lens: inverted and minified in the middle), one displacement per colour channel for dispersion.
  Chrome only; Firefox and Safari draw the plain backdrop (art3d.py gives them a blur instead).
- Emitted light (`neon_filter`): one filter on .view keeps the bright pixels, blurs them at three radii, adds them back
  as bloom, multiplies the wide ones into the scene as light falling on nearby surfaces and smears them downwards as
  reflections on a wet floor. The light follows the bodies because it is computed from the picture.

Coordinates are CSS's: y down. Light vectors point from a surface towards the light.
"""
import base64
import math
import struct
import urllib.parse
import zlib

TILT = -28.0    # degrees: gen3d.py's camera tilt (rotateX), for vectors in a camera-facing disc's frame


def norm(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def num(x):
    return f'{x:.4f}'.rstrip('0').rstrip('.') if abs(x) >= 1e-4 else '0'


def png_uri(w, h, pix):
    """An RGB PNG as a data: URI; pix(x, y) -> (r, g, b) bytes."""
    raw = b''.join(b'\0' + bytes(c for x in range(w) for c in pix(x, y)) for y in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    data = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
    return 'data:image/png;base64,' + base64.b64encode(data).decode()


def svg_uri(svg):
    return 'data:image/svg+xml,' + urllib.parse.quote(' '.join(svg.split()), safe="=/:;,'()")


def enc(c):
    """A unit-vector component as a byte (0.5 + 0.5 c)."""
    return max(0, min(255, round(127.5 + 127.5 * c)))


# ---- maps -------------------------------------------------------------------------------------------------------------
def _sphere_px(n, f):
    def pix(x, y):
        u, v = (x + .5) / n * 2 - 1, (y + .5) / n * 2 - 1
        r2 = u * u + v * v
        return f(u, v, math.sqrt(max(0, 1 - r2)), r2 < 1)
    return pix


# a hemisphere's normals, for camera-facing discs (x right, y down, z towards the viewer)
SPHERE_NORMALS = png_uri(96, 96, _sphere_px(96, lambda u, v, z, inside: (enc(u), enc(v), enc(z)) if inside else (enc(u), enc(v), 128)))


def bevel_normals(w=5, depth=.7):
    """Tangent-space normals of a face with rounded edges `w` px wide, at any size: an SVG without a viewBox draws in px.
    The edge leans out by `depth` (sine of the angle)."""
    t = depth
    mid = (t * .35, math.sqrt(1 - (t * .35) ** 2))

    def grad(gid, x1, y1, x2, y2, nx, ny):
        e = f'rgb({enc(nx * t)},{enc(ny * t)},{enc(math.sqrt(1 - t * t))})'
        m = f'rgb({enc(nx * mid[0])},{enc(ny * mid[0])},{enc(mid[1])})'
        return (f"<linearGradient id='{gid}' x1='{x1}' y1='{y1}' x2='{x2}' y2='{y2}'><stop offset='0' stop-color='{e}'/>"
                f"<stop offset='.55' stop-color='{m}'/><stop offset='1' stop-color='rgb(128,128,255)'/></linearGradient>")
    # (the bottom and right strips are drawn from the far edge: nested svgs at 100% with overflow, rects at -w)
    return svg_uri(
        f"<svg xmlns='http://www.w3.org/2000/svg' width='100%' height='100%'><defs>{grad('l', 0, 0, 1, 0, -1, 0)}"
        f"{grad('r', 1, 0, 0, 0, 1, 0)}{grad('t', 0, 0, 0, 1, 0, -1)}{grad('b', 0, 1, 0, 0, 0, 1)}</defs>"
        f"<rect width='100%' height='100%' fill='rgb(128,128,255)'/>"
        f"<rect width='100%' height='{w}' fill='url(#t)'/>"
        f"<svg y='100%' width='100%' height='{w}' overflow='visible'><rect y='-{w}' width='100%' height='{w}' fill='url(#b)'/></svg>"
        f"<rect width='{w}' height='100%' fill='url(#l)'/>"
        f"<svg x='100%' width='{w}' height='100%' overflow='visible'><rect x='-{w}' width='{w}' height='100%' fill='url(#r)'/></svg></svg>")


# ---- deferred lighting --------------------------------------------------------------------------------------------------
def _gauss(sig, n=129):
    """feFuncX table: exp(-d^2 / 2 sig^2) for d = 2x - 1 (x the encoded difference)."""
    return ' '.join(num(math.exp(-((2 * i / (n - 1) - 1) ** 2) / (2 * sig * sig))) for i in range(n))


def _sample(at, result):
    return f'<feOffset in="SourceGraphic" x="{at[0]}" y="{at[1]}" width="2" height="2"/><feTile result="{result}"/>'


def _dot(vec, col, result):
    """max(0, n . v) * col: the per-channel products 0.5 + 0.5 n_c v_c, then their sum."""
    rows = ' '.join(f'{num(2 * c)} {num(2 * c)} {num(2 * c)} 0 {num(-3 * c)}' for c in col)
    return (f'<feComposite in="N" in2="{vec}" operator="arithmetic" k1="2" k2="-1" k3="-1" k4="1"/>'
            f'<feColorMatrix values="{rows} 0 0 0 0 1" result="{result}"/>')


def deferred(fid, nmap, blocks, half_at, key, fill, amb, spec, sig, spec_col=(1, 1, 1)):
    """A deferred-lighting filter. blocks: where the albedo, key and fill blocks are (top-left, 4 px each); half_at: a
    spot of plain background (the half vector). key, fill: the lights' colours; amb: ambient (times the albedo);
    spec: the specular's strength, sig: its width (as a difference of unit vectors)."""
    (ax, ay), (lx, ly), (fx, fy) = blocks
    inv = ''.join(f'<feFunc{c} type="linear" slope="-1" intercept="1"/>' for c in 'RGB')
    pick = lambda c: ' '.join(('1' if j == c else '0') for j in range(3))
    return f'''<filter id="{fid}" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB">
<feImage href="{nmap}" preserveAspectRatio="none" result="N"/>
{_sample((ax + 1, ay + 1), 'A')}{_sample((lx + 1, ly + 1), 'L')}{_sample((fx + 1, fy + 1), 'F')}{_sample(half_at, 'H')}
{_dot('L', key, 'DK')}{_dot('F', fill, 'DF')}
<feComposite in="DK" in2="DF" operator="arithmetic" k2="1" k3="1" k4="{amb}" result="D"/>
<feComponentTransfer in="H">{inv}</feComponentTransfer>
<feComposite in="N" operator="arithmetic" k2="1" k3="1" k4="-0.5"/>
<feComponentTransfer result="g"><feFuncR type="table" tableValues="{_gauss(sig)}"/><feFuncG type="table" tableValues="{_gauss(sig)}"/><feFuncB type="table" tableValues="{_gauss(sig * 1.4)}"/></feComponentTransfer>
<feColorMatrix in="g" values="{pick(0)} 0 0 {pick(0)} 0 0 {pick(0)} 0 0 0 0 0 0 1" result="gx"/>
<feColorMatrix in="g" values="{pick(1)} 0 0 {pick(1)} 0 0 {pick(1)} 0 0 0 0 0 0 1" result="gy"/>
<feColorMatrix in="g" values="{pick(2)} 0 0 {pick(2)} 0 0 {pick(2)} 0 0 0 0 0 0 1" result="gz"/>
<feComposite in="gx" in2="gy" operator="arithmetic" k1="1"/><feComposite in2="gz" operator="arithmetic" k1="1"/>
<feColorMatrix values="{num(spec * spec_col[0])} 0 0 0 0 0 {num(spec * spec_col[1])} 0 0 0 0 0 {num(spec * spec_col[2])} 0 0 0 0 0 0 1" result="S"/>
<feComposite in="A" in2="D" operator="arithmetic" k1="1"/>
<feComposite in2="S" operator="arithmetic" k2="1" k3="1"/>
<feComposite in2="SourceAlpha" operator="in"/>
</filter>'''


def deferred_bg(albedo, key, fill, half, blocks):
    """The background that carries a deferred filter's inputs (colours; blocks as for deferred())."""
    (ax, ay), (lx, ly), (fx, fy) = blocks
    blk = lambda c, x, y: f'linear-gradient({c} 0 0) {x}px {y}px/4px 4px no-repeat'
    return f'{blk(albedo, ax, ay)},{blk(key, lx, ly)},{blk(fill, fx, fy)},{half}'


FACE_BLOCKS, FACE_HALF = ((0, 0), (4, 0), (8, 0)), (1, 5)          # (the smallest face is 20 px)
DISC = 112                                                           # px: a deferred or glass disc, scaled to its radius
DISC_BLOCKS, DISC_HALF = ((50, 52), (54, 52), (58, 52)), (40, 80)


# ---- vectors in the frames the filters see ------------------------------------------------------------------------------
def _rot(tf):
    """The rotation part of a face's transform (gen3d.py FACES), as a function on vectors."""
    import re
    ms = []
    for fn, a in re.findall(r'rotate([XY])\((-?[\d.]+)deg\)', tf):
        c, s = round(math.cos(math.radians(float(a)))), round(math.sin(math.radians(float(a))))
        ms.append((fn, c, s))

    def apply(v):
        for fn, c, s in reversed(ms):
            x, y, z = v
            v = (x * c + z * s, y, -x * s + z * c) if fn == 'Y' else (x, y * c - z * s, y * s + z * c)
        return v
    return apply


def face_axes(tf):
    """A face's local x, y and z (its normal) in the body's frame: signed unit axes."""
    r = _rot(tf)
    return [r(e) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]


def _term(coef, comp):
    """coef * comp, comp a number or a CSS expression."""
    if isinstance(comp, (int, float)):
        return None if abs(coef * comp) < 1e-6 else num(coef * comp)
    return comp if coef == 1 else (f'-1 * {comp}' if coef == -1 else f'{num(coef)} * {comp}')


def body_vec(vec):
    """World vector `vec` (numbers or CSS expressions) in the body's frame, R^T vec: three expressions of the body's
    rotation (gen3d.py's --r<row><col>). A face's axes are signed axes of the body, so a vector in a face's frame is
    these components permuted (face_vec): computed once per body, not once per face."""
    return [' + '.join(f'var(--r{rr}{j}) * {t}' for rr in range(3) if (t := _term(1, vec[rr])) is not None) or '0'
            for j in range(3)]


def face_vec(axis, names):
    """The component along signed body axis `axis` of a vector whose body-frame components are var(--<names[j]>)."""
    j = next(i for i in range(3) if axis[i])
    return f'var(--{names[j]})' if axis[j] > 0 else f'-1 * var(--{names[j]})'


def rgb(exprs):
    """A colour carrying a vector (each component 0.5 + 0.5 c)."""
    return 'rgb(' + ' '.join(f'calc(127.5 + 127.5 * ({e}))' for e in exprs) + ')'


def view_vec(L):
    """A world vector in a camera-facing disc's frame (x right, y down, z to the viewer): rotateX(TILT) rotateY(yaw)."""
    c, s = 'cos(var(--yaw) * 1rad)', 'sin(var(--yaw) * 1rad)'
    ct, st = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))
    x = f'({num(L[0])} * {c} + {num(L[2])} * {s})'
    z1 = f'({num(-L[0])} * {s} + {num(L[2])} * {c})'
    return x, f'({num(L[1] * ct)} - {z1} * {num(st)})', f'({num(L[1] * st)} + {z1} * {num(ct)})'


def view_half(L):
    """The half vector of light L and the viewer, in a disc's frame."""
    x, y, z = view_vec(L)
    n = f'sqrt({x} * {x} + {y} * {y} + ({z} + 1) * ({z} + 1))'
    return f'{x} / {n}', f'{y} / {n}', f'({z} + 1) / {n}'


def world_half(L):
    """The half vector of L and the direction to the camera, in world space, as CSS expressions of --yaw (the camera
    looks from V = (-cos t sin yaw, sin t, cos t cos yaw), t = TILT)."""
    ct, st = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))
    s, c = 'sin(var(--yaw) * 1rad)', 'cos(var(--yaw) * 1rad)'
    hx, hy, hz = f'({num(L[0])} - {num(ct)} * {s})', num(L[1] + st), f'({num(L[2])} + {num(ct)} * {c})'
    n = f'sqrt({hx} * {hx} + {hy} * {hy} + {hz} * {hz})'
    return f'{hx} / {n}', f'{hy} / {n}', f'{hz} / {n}'


# ---- projected shadows --------------------------------------------------------------------------------------------------
# (ui3d.css's .bd: the rotation matrix from the quaternion's vector part)
ROTATION = ('--Rw:calc(sqrt(max(0, 1 - var(--Ri) * var(--Ri) - var(--Rj) * var(--Rj) - var(--Rk) * var(--Rk))));'
            '--r00:calc(1 - 2 * (var(--Rj) * var(--Rj) + var(--Rk) * var(--Rk)));--r01:calc(2 * (var(--Ri) * var(--Rj) - var(--Rk) * var(--Rw)));'
            '--r02:calc(2 * (var(--Ri) * var(--Rk) + var(--Rj) * var(--Rw)));--r10:calc(2 * (var(--Ri) * var(--Rj) + var(--Rk) * var(--Rw)));'
            '--r11:calc(1 - 2 * (var(--Ri) * var(--Ri) + var(--Rk) * var(--Rk)));--r12:calc(2 * (var(--Rj) * var(--Rk) - var(--Ri) * var(--Rw)));'
            '--r20:calc(2 * (var(--Ri) * var(--Rk) - var(--Rj) * var(--Rw)));--r21:calc(2 * (var(--Rj) * var(--Rk) + var(--Ri) * var(--Rw)));'
            '--r22:calc(1 - 2 * (var(--Ri) * var(--Ri) + var(--Rj) * var(--Rj)))')
R_MATRIX = ('matrix3d(var(--r00),var(--r10),var(--r20),0,var(--r01),var(--r11),var(--r21),0,var(--r02),var(--r12),var(--r22),0,'
            '0,0,0,1)')


def shadow_css(L, ink='#000', opacity=.5, blur=1.2, spread=.035, disc_bg=None):
    """Static rules for the bodies' projected shadows along light L, and the per-frame ones (returned separately).

    .ps lies in the floor plane under the body (its local z is up); the filter on it flattens what is inside onto that
    plane. .pb puts the body back at its height (rotateX(-90deg) translateY(Ry)) and shears it along the light first,
    (u, v, w) -> (u + w Lx/Ly, v + w Lz/Ly, w), so that flattening drops each point where its ray along L meets the floor.
    .pb then turns the copy like the body, with ui3d.css's .bd formulas. A sphere's shadow is a disc facing the light,
    sheared the same way: an ellipse."""
    sx, sz = L[0] / L[1], L[2] / L[1]
    shear = f'matrix3d(1,0,0,0,0,1,0,0,{num(sx)},{num(sz)},1,0,0,0,0,1)'
    e1 = norm(cross(L, (0, 0, 1)))
    e2 = cross(L, e1)
    face_l = f'matrix3d({",".join(num(c) for c in e1)},0,{",".join(num(c) for c in e2)},0,{",".join(num(c) for c in L)},0,0,0,0,1)'
    st = f"""
.bw>.ps{{display:block;width:0;height:0;opacity:{opacity};pointer-events:none}}
.ps>*{{position:absolute;left:0;top:0;display:block}}
.pb{{width:0;height:0;transform-style:preserve-3d}}
.pb>*{{position:absolute;left:0;top:0;display:block}}
.pb .g{{background:{ink}}}
.pd{{width:{2 * 28}px;height:{2 * 28}px;margin:-28px 0 0 -28px;border-radius:50%;background:{disc_bg or ink}}}"""
    frame = (f'.ps{{--Ry:inherit;--Ri:inherit;--Rj:inherit;--Rk:inherit;'
             f'transform:translateY(calc(var(--Ry) * -1px - 0.6px)) rotateX(90deg);filter:blur(calc({blur}px - var(--Ry) * {spread}px))}}'
             f'.pb{{--Ry:inherit;--Ri:inherit;--Rj:inherit;--Rk:inherit;{ROTATION};'
             f'transform:{shear} rotateX(-90deg) translateY(calc(var(--Ry) * 1px)) {R_MATRIX}}}'
             f'.pd{{--Ry:inherit;transform:{shear} rotateX(-90deg) translateY(calc(var(--Ry) * 1px)) {face_l} scale(calc(var(--r) / 28))}}')
    # (Safari 26: an explicit inherit of a registered property isn't re-applied when the parent's changes; gen3d.py's
    # "WebKit: explicit inherit" block gives .bw inherited copies, which reach .ps, .pb and .pd as they are)
    webkit = '.ps,.pd{--Ry:var(--Qy)}.pb{--Ry:var(--Qy);--Ri:var(--Qi);--Rj:var(--Qj);--Rk:var(--Qk)}'
    return st, frame, webkit


# ---- glass ------------------------------------------------------------------------------------------------------------------
def _ball(u, v, z, inside):
    if not inside:
        return 128, 128, 128
    k = -1.7 * z + 0.15 * (1 - z)      # along the radius: inverted in the middle, a little outwards at the rim
    return enc(u * k / 2), enc(v * k / 2), 128


BALL_MAP = png_uri(128, 128, _sphere_px(128, _ball))


def _dispersed(src, nmap, scales, extra=''):
    """feDisplacementMap of `src` by the map, once per channel with its own scale, recombined."""
    out = [f'<feImage href="{nmap}" preserveAspectRatio="none" result="m"/>']
    for c, sc in zip('RGB', scales):
        keep = ' '.join(' '.join('1' if (r == j == 'RGB'.index(c)) else '0' for j in range(5)) for r in range(3))
        out.append(f'<feDisplacementMap in="{src}" in2="m" scale="{sc}" xChannelSelector="R" yChannelSelector="G"/>'
                   f'<feColorMatrix values="{keep} 0 0 0 1 0" result="d{c}"/>')
    out.append('<feComposite in="dR" in2="dG" operator="arithmetic" k2="1" k3="1"/>'
               f'<feComposite in2="dB" operator="arithmetic" k2="1" k3="1"/>{extra}')
    return ''.join(out)


def glass_ball_filter(fid):
    """The backdrop behind a DISC-px disc, seen through a glass ball."""
    s = DISC * .9
    return (f'<filter id="{fid}" x="0" y="0" width="{DISC}" height="{DISC}" filterUnits="userSpaceOnUse" '
            f'primitiveUnits="userSpaceOnUse" color-interpolation-filters="sRGB">'
            + _dispersed('SourceGraphic', BALL_MAP, (num(s * .95), num(s), num(s * 1.06)),
                         '<feColorMatrix type="saturate" values="1.25"/>') + '</filter>')


def glass_slab_filter(fid, nmap, scale=14):
    """The backdrop behind a face, through a slab of glass with bevelled edges: the edges bend it, the rest is a little
    blurred."""
    return (f'<filter id="{fid}" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB">'
            '<feGaussianBlur in="SourceGraphic" stdDeviation="0.8" edgeMode="duplicate" result="bl"/>'
            + _dispersed('bl', nmap, (scale * .9, scale, scale * 1.12), '<feColorMatrix type="saturate" values="1.2"/>')
            + '</filter>')


def caustics(size=256, seed=3, freq=.011):
    """A tile of caustic light: thin bright lines where two noises cross the middle (feTurbulence, stitched)."""
    t = ' '.join(num(max(0, 1 - abs(i / 32 - .5) * 12) ** 1.5) for i in range(33))
    return svg_uri(f"""<svg xmlns='http://www.w3.org/2000/svg' width='{size}' height='{size}'>
      <filter id='c' x='0' y='0' width='100%' height='100%' color-interpolation-filters='sRGB'>
      <feTurbulence type='fractalNoise' baseFrequency='{freq}' numOctaves='2' seed='{seed}' stitchTiles='stitch'/>
      <feComponentTransfer><feFuncR type='table' tableValues='{t}'/><feFuncG type='table' tableValues='{t}'/>
      <feFuncA type='table' tableValues='1 1'/></feComponentTransfer>
      <feColorMatrix values='0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  .6 .6 0 0 0' result='w'/>
      <feGaussianBlur stdDeviation='.6'/>
      <feColorMatrix values='0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 1.6 0'/></filter>
      <rect width='100%' height='100%' filter='url(#c)'/></svg>""")


# ---- emitted light ----------------------------------------------------------------------------------------------------------
def neon_filter(fid, gain=1.15, gamma=2.8, spill=(2.2, 3.5), lit=(1.5, .3), bloom=(1.1, .5), refl=.7):
    """Bloom, light spill and wet-floor reflections from the bright pixels of the picture (on .view)."""
    ft = ''.join(f'<feFunc{c} type="gamma" exponent="{gamma}" amplitude="{gain}"/>' for c in 'RGB')
    return f'''<filter id="{fid}" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB">
<feComponentTransfer in="SourceGraphic" result="E">{ft}</feComponentTransfer>
<feGaussianBlur in="E" stdDeviation="3" result="b1"/>
<feGaussianBlur in="E" stdDeviation="12" result="b2"/>
<feGaussianBlur in="E" stdDeviation="34" result="b3"/>
<feComposite in="b2" in2="b3" operator="arithmetic" k2="{spill[0]}" k3="{spill[1]}" result="spill"/>
<feComposite in="SourceGraphic" in2="spill" operator="arithmetic" k1="{lit[0]}" k2="{lit[1]}" result="lit"/>
<feGaussianBlur in="E" stdDeviation="1.5 13"/><feOffset dy="20" result="refl"/>
<feComposite in="lit" in2="b1" operator="arithmetic" k2="1" k3="{bloom[0]}"/>
<feComposite in2="b2" operator="arithmetic" k2="1" k3="{bloom[1]}"/>
<feComposite in2="refl" operator="arithmetic" k2="1" k3="{refl}"/>
</filter>'''


def spot_floor_filter(fid, w, h, L, dist=700, col='#fff6ea', cone=55, falloff=5, amb=.3, bump=.5, gloss=.25):
    """A floor (w x h px, in its own plane) lit per pixel by a spotlight at `dist` along L above the tray's centre,
    over a fine bump (turbulence in alpha): diffuse times the floor's own colour, plus a soft sheen."""
    lx, ly, lz = w / 2 + dist * L[0], h / 2 + dist * L[2], -dist * L[1]
    spot = (f'<feSpotLight x="{num(lx)}" y="{num(ly)}" z="{num(lz)}" pointsAtX="{w / 2}" pointsAtY="{h / 2}" pointsAtZ="0" '
            f'specularExponent="{falloff}" limitingConeAngle="{cone}"/>')
    return f'''<filter id="{fid}" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency=".7" numOctaves="2" seed="5" result="n"/>
<feDiffuseLighting in="n" surfaceScale="{bump}" diffuseConstant="1.05" lighting-color="{col}" result="d">{spot}</feDiffuseLighting>
<feSpecularLighting in="n" surfaceScale="{bump * 2}" specularConstant="{gloss}" specularExponent="18" lighting-color="{col}" result="s">{spot}</feSpecularLighting>
<feComposite in="SourceGraphic" in2="d" operator="arithmetic" k1="1" k2="{amb}" result="lit"/>
<feComposite in="s" in2="SourceAlpha" operator="in"/>
<feComposite in2="lit" operator="arithmetic" k2="1" k3="1"/>
</filter>'''
