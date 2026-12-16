"""props.py: decorative props, for the visuals experiments (experiments/visuals/README.md).

PROPS=<names> (comma-separated, or `all`) picks which are built; gen.py puts them in every scene copy: the eye's view
gets `eye`, the portals' full copies `full`, the light copies (.lo) `lo`. Nothing here is a physics body: props are
drawn only. Each prop is a function returning dict(eye=, full=, lo=, css=) (html strings, labelled CSS).

The costs (README): a static face costs no style at all (it never restyles: its container inherits nothing that
changes) but it is a layer in the 3D sort every frame; solid-colour faces (mesh.py's homography quads) never raster;
compositor animations (transform, opacity keyframes on a leaf) cost no style; anything that reads the eye restyles
every frame the eye moves.
"""
import base64, math, os, random, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh as M
import robot as R
sys.path.insert(0, os.path.join(HERE, '..', '..', 'shared', 'py'))
import csslabel as lbl

ASSETS = os.path.join(HERE, '..', 'textures', 'props')


def uri(name):
    p = os.path.join(ASSETS, name)
    mime = {'png': 'image/png', 'webp': 'image/webp', 'jpg': 'image/jpeg', 'webm': 'video/webm', 'svg': 'image/svg+xml'}[name.rsplit('.', 1)[1]]
    return f'data:{mime};base64,' + base64.b64encode(open(p, 'rb').read()).decode()


class Faces:
    """A mesh's faces as CSS: one class per face (.<pre><i>), placed by matrix3d, solid colours."""
    def __init__(self, pre):
        self.pre, self.n, self.css, self.html = pre, 0, [], []

    def add(self, mesh, mode='homog', grow_by=0.6):
        for m, c, k in M.faces(mesh, mode, grow_by):
            cls = f'{self.pre}{self.n}'
            self.n += 1
            mm = ','.join(M.fmt(v) for v in m)
            if k == 'q':
                self.css.append(f'.{cls}{{background:{c};transform:matrix3d({mm})}}')
                self.html.append(f'<i class="pf mq {cls}"></i>')
            else:
                self.css.append(f'.{cls}{{border-color:{c} transparent transparent transparent;transform:matrix3d({mm})}}')
                self.html.append(f'<i class="pf mt {cls}"></i>')
        return self

    def take(self):
        h, self.html = ''.join(self.html), []
        return h


BASE_CSS = (lbl.section('Props', 'props.py: drawn only, no physics; static faces never restyle (.props inherits nothing that changes)') +
            # (every rule keyed by a class: a rule whose last compound is a type, like `.props i`, is tried on every
            # element of that type restyled, the engine's register cells each pass)
            '.props{position:absolute;left:0;top:0;transform-style:preserve-3d}'
            '.pg{position:absolute;left:0;top:0;transform-style:preserve-3d}'
            '.pf{position:absolute;left:0;top:0;display:block;transform-origin:0 0;backface-visibility:hidden}'
            f'.mq{{width:{M.S}px;height:{M.S}px}}'
            f'.mt{{width:0;height:0;border-style:solid;border-width:{M.S}px {M.S}px 0 0}}')


def at(x, y, z, inner, extra=''):
    return f'<div class="pg" style="transform:translate3d({M.fmt(x)}px,{M.fmt(y)}px,{M.fmt(z)}px){extra}">{inner}</div>'


# ---------------------------------------------------------------------------------------------- LOD
# A mesh prop costs a layer per face in every scene copy it is in, every frame the camera moves (draw properties,
# commit, the 3D sort). So a mesh prop is a Lod: in the eye's view a wrapper (.lod) works out, every frame the eye
# moves, how far the eye is and whether the prop is in the view's horizontal frustum, and shows the mesh (.lm) only
# when it is near and in view, its impostor (.ls: a billboard of a pre-rendered 8-direction atlas,
# experiments/visuals/impostor.py) when it is far and in view, and nothing otherwise (display: none: no layers, no
# style below). The portals' full copies get the impostor only; the light copies nothing.
# Cost: one small restyle per Lod per frame the eye moves (+ the impostor's, when it shows).
HFOV = math.atan2(960 / 2, 560.0)      # half the view's horizontal field (gen.py VIEW_W, PERSP)
VFOV = math.atan2(540 / 2, 560.0)      # and vertical (VIEW_H)
LOOK = math.radians(22)               # + the pointer's look and the easing (gen.py's windows use 15%)
LOD_NEAR = int(os.environ.get('LOD_NEAR', 420))
LOD_CSS = (lbl.group('Level of detail', 'mesh props: the mesh near and in view, the impostor far and in view, else nothing') +
    ''.join(f"@property --{n}{{syntax:'<number>';inherits:false;initial-value:0}}" for n in ('lx', 'ly', 'lz', 'lr', 'lnd', 'ldx', 'ldz', 'ldd')) +
    ''.join(f"@property --{n}{{syntax:'<integer>';inherits:false;initial-value:0}}" for n in ('lvis', 'lvv', 'lnear', 'lm', 'lsv', 'lsd')) +
    '.plod{position:absolute;left:0;top:0;transform-style:preserve-3d;--vex:inherit;--vey:inherit;--vez:inherit;--vyt:inherit;--cpt:inherit}'
    '.plod>.lod{position:absolute;left:0;top:0;transform-style:preserve-3d;--vex:inherit;--vey:inherit;--vez:inherit;--vyt:inherit;--cpt:inherit;'
    '  --ldx:calc(var(--lx) - var(--vex));--ldz:calc(var(--lz) - var(--vez));--ldd:hypot(var(--ldx), var(--ldz));'
    # (in view: the angle between the view's forward (sin yaw, -cos yaw) and the prop, under half the field + the look +
    # the prop's own angular radius)
    f'  --lvis:calc(sign(max(0, {HFOV + LOOK:.4f} + atan2(var(--lr), var(--ldd)) / 1rad'
    '    - atan2(abs(sin(var(--vyt) * 1rad) * var(--ldz) + cos(var(--vyt) * 1rad) * var(--ldx)), sin(var(--vyt) * 1rad) * var(--ldx) - cos(var(--vyt) * 1rad) * var(--ldz)) / 1rad)));'
    # (and vertically: the prop's elevation (up positive; y points down) against the pitch (--cpt: up positive))
    f'  --lvv:calc(sign(max(0, {VFOV + LOOK:.4f} + atan2(var(--lr), hypot(var(--ldd), var(--vey) - var(--ly))) / 1rad'
    '    - abs(atan2(calc(var(--vey) - var(--ly)), var(--ldd)) / 1rad - var(--cpt)))));'
    '  --lnear:calc(sign(max(0, var(--lnd) - var(--ldd))));--lm:calc(var(--lvis) * var(--lvv) * var(--lnear));--lsv:calc(var(--lvis) * var(--lvv) * (1 - var(--lnear)))}'
    # (the portals' copies: the impostor always; they have no yaw, and they are small)
    '.vc>.plod>.lod{--lm:0;--lsv:1}'
    '.lod>.lm{position:absolute;left:0;top:0;transform-style:preserve-3d;--lm:inherit;display:if(style(--lm: 1): block; else: none)}'
    '.lod>.lm:has(>.hobb),.lod:has(>.hobb){--vex:inherit;--vey:inherit;--vez:inherit;--lx:inherit;--lz:inherit}'
    # (a LodWorld's far HTML sits in a shift wrapper (.pg): it passes the eye on to the billboards in it, or the robot's
    # far sprite faced the origin)
    '.lod>.lf>.pg{--vex:inherit;--vey:inherit;--vez:inherit}'
    '.lod>.lf{position:absolute;left:0;top:0;transform-style:preserve-3d;--lsv:inherit;--vex:inherit;--vey:inherit;--vez:inherit;display:if(style(--lsv: 1): block; else: none)}'
    '.lod>.ls,.plod .lod>.ls{position:absolute;display:if(style(--lsv: 1): block; else: none);transform-origin:50% 100%;backface-visibility:hidden;'
    '  --lsv:inherit;--vex:inherit;--vez:inherit;--lx:inherit;--lz:inherit;'
    '  --lsd:mod(round(calc(atan2(calc(var(--vex) - var(--lx)), calc(var(--vez) - var(--lz))) / 45deg)), 8);'
    '  transform:rotateY(atan2(calc(var(--vex) - var(--lx)), calc(var(--vez) - var(--lz))));'
    '  background-size:100% 800%;background-position:0 calc(var(--lsd) * 100% / 7);background-repeat:no-repeat}')
LODS = []      # (name, dict) of the Lods built, for impostor.py


def Lod(name, X, Y, Z, r, h, mesh, css, near=None, full=None, lo='', far=None, cy=None, full_eye=False):
    """A mesh prop at (X, Y, Z) (its local origin: the base's centre), bounding radius r and height h (local y from -h
    to 0); mesh: its HTML in local coordinates; css: its faces' rules. near: the mesh within this distance, its
    impostor beyond (None: LOD_NEAR; 1e5: no impostor, only culled out of view). full, lo: what the portals' copies
    draw (local coordinates; full None: the impostor if there is one, else the mesh). full_eye: the copies draw `full`
    inside the Lod's wrapper, which passes them the copy's eye (--vex...) and the prop's place (--lx, --lz): for a
    billboard (in a plain .pg it faced a fixed direction through the portals)."""
    d = dict(name=name, x=X, y=Y, z=Z, r=r, h=h, mesh=mesh, css=css, near=LOD_NEAR if near is None else near, full=full, lo=lo, far=far,
             cy=Y - h / 2 if cy is None else cy, full_eye=full_eye)
    LODS.append((name, d))
    return dict(lod=d, css=css, eye='', full='', lo='')


def LodWorld(name, c, r, h, html, css, near=1e5, full=None, lo='', far=None):
    """A Lod whose HTML is in world coordinates, culled around the point c (its bounding centre; r its radius)."""
    sh = lambda t: at(-c[0], -c[1], -c[2], t) if t else t
    return Lod(name, c[0], c[1], c[2], r, h, sh(html), css, near, sh(full) if full is not None else None, sh(lo), sh(far) if far else None, cy=c[1])


def imp_name(name):
    return f'imp_{name}.webp'


# ---------------------------------------------------------------------------------------------- reactor
def reactor(C):
    """A static lathe mesh (a generator column in the back-right corner) with a spinning torus-knot core: the core
    turns by a compositor transform animation of its group (no style), the column never changes."""
    X, Z = C['WX'] - 120, -C['WZ'] + 120
    F = Faces('rc')
    steel, dark, teal, glow = '#7d8794', '#3a4048', '#19d3c5', ('#ffb347', 0.85)
    seg = 12
    # the base: a plinth, a column with rings, a cage over the core, a cap (radius, y) from the top down
    bands = [
        (dark, [(0, -300), (52, -300), (60, -292), (60, -276)]),         # cap top
        (steel, [(60, -276), (64, -270), (64, -258)]),
        (teal, [(64, -258), (64, -252)]),
        (steel, [(64, -252), (50, -244)]),
    ]
    for col, prof in bands:
        F.add([(p, (col, 0.9) if col == teal else col) for p in M.lathe(prof, seg)])
    # the cage: 6 posts (thin boxes) from the cap down to the column
    for k in range(6):
        a = 2 * math.pi * k / 6 + 0.26
        px, pz = 54 * math.cos(a), 54 * math.sin(a)
        F.add([(p, dark) for p in M.box((px - 3, -244, pz - 3), (px + 3, -120, pz + 3))])
    bands2 = [
        (steel, [(50, -120), (64, -112), (64, -100)]),
        (teal, [(64, -100), (64, -94)]),
        (steel, [(64, -94), (58, -86), (58, -40)]),
        (dark, [(58, -40), (74, -32), (80, -20), (80, 0)]),
    ]
    for col, prof in bands2:
        F.add([(p, (col, 0.9) if col == teal else col) for p in M.lathe(prof, seg)])
    col_html = F.take()
    # the core: an icosahedron (convex: no splits in the sort) and two glowing ring cutouts, each turning on the
    # compositor
    F.add([(p, glow) for p in M.icosahedron(19)])
    core = F.take()
    nf = F.n
    css = (lbl.group('Reactor', f'a lathe mesh and a spinning core ({nf} solid quads: no raster), two ring cutouts') + ''.join(F.css) +
           '.rcore{animation:rcspin 9s linear infinite}'
           '@keyframes rcspin{from{transform:translateY(-182px) rotateY(0deg) rotateX(18deg)}to{transform:translateY(-182px) rotateY(360deg) rotateX(18deg)}}'
           '.rring{width:96px;height:96px;margin:-48px 0 0 -48px;transform-origin:50% 50%;backface-visibility:visible;border-radius:50%;'
           '  box-shadow:0 0 0 3px rgb(255 190 90/.95),0 0 10px 4px rgb(255 160 60/.55),inset 0 0 8px 2px rgb(255 160 60/.5)}'
           '.rring.rr0{animation:rr0 3.1s linear infinite}.rring.rr1{width:118px;height:118px;margin:-59px 0 0 -59px;animation:rr1 4.7s linear infinite}'
           '@keyframes rr0{from{transform:translateY(-182px) rotateX(70deg) rotateZ(0deg)}to{transform:translateY(-182px) rotateX(70deg) rotateZ(360deg)}}'
           '@keyframes rr1{from{transform:translateY(-182px) rotateY(0deg) rotateX(-58deg)}to{transform:translateY(-182px) rotateY(-360deg) rotateX(-58deg)}}')
    col_html += '<i class="pf rring rr0"></i><i class="pf rring rr1"></i>'
    return Lod('reactor', X, 0, Z, 82, 302, col_html + f'<div class="pg rcore">{core}</div>', css)


# ---------------------------------------------------------------------------------------------- ceiling fan
def fan(C):
    """A ceiling fan: a hub (lathe) and six pitched blades, turned by a compositor animation."""
    F = Faces('fn')
    hub = '#2b3138'
    F.add([(p, hub) for p in M.lathe([(14, 0), (14, 34), (26, 50), (0, 58)], 6)])
    hub_h = F.take()
    for k in range(6):
        a = 2 * math.pi * k / 6
        ca, sa = math.cos(a), math.sin(a)
        # a blade: a thin slab from r 24 to 150, 26 wide, pitched 14 degrees
        def P(r, w, h):
            pitch = math.radians(14)
            y = 52 + w * math.sin(pitch) + h
            ww = w * math.cos(pitch)
            return (r * ca - ww * sa, y, r * sa + ww * ca)
        top = [P(24, -13, 0), P(150, -16, 0), P(150, 16, 0), P(24, 13, 0)]
        bot = [P(24, 13, 3), P(150, 16, 3), P(150, -16, 3), P(24, -13, 3)]
        F.add([(bot, '#8a949f')])     # (seen from below only: one quad a blade, its underside)
    blades = F.take()
    css = (lbl.group('Ceiling fan', f'{F.n} solid quads, the blades turned on the compositor') + ''.join(F.css) +
           '.fblades{animation:fnspin 2.4s linear infinite}@keyframes fnspin{to{transform:rotateY(360deg)}}')
    h = hub_h + f'<div class="pg fblades">{blades}</div>'
    return Lod('fan', 0, -C['CEIL'], 120, 150, 60, h, css, near=1e5, full='', cy=-C['CEIL'] + 40)


# ---------------------------------------------------------------------------------------------- sprites
# Doom-style directional sprites: a billboard turned to the eye (the spheres' discs' transform) showing one cell of an
# atlas pre-rendered from the robot's 3D model (experiments/visuals/atlas.py, .js): its row the view direction, the
# angle from the robot's facing to the eye in eighths, its column the walk frame (a stepped animation). One layer each;
# it restyles every frame the eye moves (its transform and row read the eye) and every walk frame.
SPR_W = 100        # the atlas cell's size in world px (atlas.py: 100 model px a cell)
SPR_TILT = 72      # the most a sprite tilts towards an eye above or below it (degrees)
SPRITE_CSS = (lbl.group('Directional sprites', 'billboards that pick their atlas cell by the eye\'s direction (row) and walk frame (column)') +
    # (names checked against the engine's: --sx is the pointer's, --ln the engine's own)
    "@property --spt{syntax:'<number>';inherits:false;initial-value:0}"
    "@property --spx{syntax:'<number>';inherits:false;initial-value:0}@property --spz{syntax:'<number>';inherits:false;initial-value:0}"
    "@property --spf{syntax:'<number>';inherits:false;initial-value:0}@property --spd{syntax:'<number>';inherits:false;initial-value:0}"
    "@property --spe{syntax:'<angle>';inherits:false;initial-value:0deg}"
    # (--spb, unregistered and static: the floor's height under a group of sprites, set on .sprites (0: the floor))
    '.sprites{position:absolute;left:0;top:0;transform-style:preserve-3d;--vex:inherit;--vey:inherit;--vez:inherit}'
    # a sprite's group (.spg: its patrol's numbers, and the eye passed on) holds its shadow's wrapper (.spw: the patrol
    # walked smoothly on the compositor, translate keyframes) and the billboard, which places itself
    '.spg{position:absolute;left:0;top:0;transform-style:preserve-3d;--vex:inherit;--vey:inherit;--vez:inherit}'
    '.spw{position:absolute;left:0;top:0;transform-style:preserve-3d;will-change:transform}'
    '.sps{position:absolute;left:-34px;top:-34px;width:68px;height:68px;border-radius:50%;display:block;'
    '  background:radial-gradient(closest-side,rgb(0 0 0/.55),rgb(0 0 0/0));transform:translateY(-0.5px) rotateX(90deg)}'
    # the billboard: placed by the patrol parameter (--spt) in steps, one per walk frame, on the same clock as its walk
    # frames: both are main-thread style of this one element, so the frame and the place change in the same rendered
    # frame (placed by the compositor, the step landed a frame or two before the main thread's new walk frame, under
    # load: the planted foot hopped forward and back, 16 times a second); turned to the eye about y, then tilted back about its feet towards an eye above it (or forward to one below: from straight
    # above or below an upright billboard is edge-on, a sliver; through a floor or ceiling portal that's the usual view),
    # at most SPR_TILT so it never lies in the floor; its row: the eye's angle from the facing, in eighths; its column:
    # the walk frame
    f'.spr{{position:absolute;left:{-SPR_W / 2}px;top:{-SPR_W * 0.93}px;width:{SPR_W}px;height:{SPR_W}px;display:block;transform-origin:50% 93%;'
    '  --vex:inherit;--vey:inherit;--vez:inherit;'
    '  --spx:calc(var(--x0) + (var(--x1) - var(--x0)) * (1 - abs(1 - 2 * var(--spt))));'
    '  --spz:calc(var(--z0) + (var(--z1) - var(--z0)) * (1 - abs(1 - 2 * var(--spt))));'
    # (the facing: out until the turn (the step at --spt 0.5, which --sq sits half a step before), back after)
    '  --spf:calc(atan2(calc((var(--x1) - var(--x0)) * sign(var(--sq) - var(--spt))), calc((var(--z1) - var(--z0)) * sign(var(--sq) - var(--spt)))) / 1deg);'
    '  --spd:mod(round(calc((atan2(calc(var(--vex) - var(--spx)), calc(var(--vez) - var(--spz))) / 1deg - var(--spf)) / 45)), 8);'
    f'  --spe:clamp(-{SPR_TILT}deg, atan2(calc(var(--spb, 0) - {SPR_W * 0.45} - var(--vey)), hypot(calc(var(--vex) - var(--spx)), calc(var(--vez) - var(--spz)))), {SPR_TILT}deg);'
    '  transform:translate3d(calc(var(--spx) * 1px), 0, calc(var(--spz) * 1px)) rotateY(atan2(calc(var(--vex) - var(--spx)), calc(var(--vez) - var(--spz)))) rotateX(var(--spe));'
    f'  background:url(__PROP_robot.webp__) 0 0/{R.FRAMES * 100}% 800% no-repeat;background-position-y:calc(var(--spd) * 100% / 7)}}'
    '@keyframes sppt{from{--spt:0}to{--spt:1}}'
    f'@keyframes spwalk{{from{{background-position-x:0%}}to{{background-position-x:{R.FRAMES * 100 / (R.FRAMES - 1):.4f}%}}}}')

SP_N = [0]


def snap(x0, z0, x1, z1):
    """(x1, z1) moved along the patrol so that it is a whole number of strides from (x0, z0): each way then takes a
    whole number of steps, and the robot turns with both feet down (no foot moves)"""
    d = math.hypot(x1 - x0, z1 - z0)
    m = max(1, round(d / R.STRIDE))
    k = m * R.STRIDE / d
    return x0 + (x1 - x0) * k, z0 + (z1 - z0) * k


def sprite(x0, z0, x1, z1, delay=0.0):
    """A sprite robot pacing between (x0, z0) and (x1, z1) (snapped to whole strides) on the floor at its walk's speed:
    the billboard places itself in steps, one per walk frame (robot.FRAMES a cycle), so a frame's planted foot is on
    the same spot of floor as the last frame's (moving on smoothly, each frame's foot slid forward until the next
    snapped it back: the feet glided); its shadow follows smoothly on the compositor."""
    x1, z1 = snap(x0, z0, x1, z1)
    x1, z1 = round(x1, 3), round(z1, 3)
    T = 2 * math.hypot(x1 - x0, z1 - z0) / R.SPEED
    n = round(T / 2 / (R.CYCLE / R.FRAMES))            # (steps each way: a whole number of half cycles)
    k = SP_N[0]; SP_N[0] += 1
    dl = -delay * T
    kf = (f'@keyframes spw{k}{{0%{{transform:translate3d({x0}px,0,{z0}px)}}50%{{transform:translate3d({x1}px,0,{z1}px)}}'
          f'100%{{transform:translate3d({x0}px,0,{z0}px)}}}}.spw.sw{k}{{animation:spw{k} {T:.4f}s linear {dl:.4f}s infinite}}'
          # (2n steps of the patrol parameter, each a walk frame long; the walk on the same delay)
          f'.spr.sp{k}{{animation:sppt {T:.4f}s steps({2 * n}) {dl:.4f}s infinite,spwalk {R.CYCLE}s steps({R.FRAMES}) {dl:.4f}s infinite}}')
    return (f'<div class="spg" style="--x0:{x0};--z0:{z0};--x1:{x1};--z1:{z1};--sq:{0.5 - 0.25 / n:.6f}">'
            f'<div class="spw sw{k}"><i class="sps"></i></div><i class="spr sp{k}"></i></div>', kf)


def sprites(C):
    """A crowd of sprite robots on the floor (eye and full copies; none in the light copies)."""
    sp = [sprite(*a) for a in [
        (80, 260, 470, 260, 0.0), (470, -60, 470, 420, 0.3), (-180, 470, 180, 470, 0.6),
        (-470, 120, -470, 460, 0.15), (40, -380, 420, -380, 0.8), (-120, -10, 120, 120, 0.45)]]
    h = '<div class="sprites">' + ''.join(a for a, b in sp) + '</div>'
    return dict(eye='', full='', lo='', css=SPRITE_CSS + ''.join(b for a, b in sp), eyes=h, fulls=h, los='')


# ---------------------------------------------------------------------------------------------- robot (live 3D)
def robot3d(C):
    """The same robot as a live 3D model pacing the ledge: its joints and its path are CSS keyframes (compositor
    only, no style per frame). In the portals' copies it is its sprite (one layer for ~80), on the same timeline."""
    p = max((q for q in C['PLATS'] if q['bot'] > 0), key=lambda q: q['hx'])     # (the lab's ledge: the widest one off the floor)
    y = -p['top']
    xa, xb, z = p['x'] - p['hx'] + 40, p['x'] - 60, p['z'] + p['hz'] - 34
    xb = round(snap(xa, z, xb, z)[0], 3)      # (whole strides: it turns with both feet down, its joints' cycle in step)
    T = 2 * (xb - xa) / R.SPEED
    h, css, n = R.html_css('rb', Faces, live=True)
    path = (f'@keyframes rbpath{{0%{{transform:translate3d({xa}px,{y}px,{z}px) rotateY(90deg)}}'
            f'49.99%{{transform:translate3d({xb}px,{y}px,{z}px) rotateY(90deg)}}50%{{transform:translate3d({xb}px,{y}px,{z}px) rotateY(-90deg)}}'
            f'99.99%{{transform:translate3d({xa}px,{y}px,{z}px) rotateY(-90deg)}}100%{{transform:translate3d({xa}px,{y}px,{z}px) rotateY(90deg)}}}}'
            f'.rbp{{animation:rbpath {T:.4f}s linear infinite}}')
    eye = f'<div class="pg rbp">{h}<i class="pf rbs"></i></div>'
    mid = ((xa + xb) / 2, y - 45, z)
    css = (lbl.group('Patrol robot (live 3D)', f'{n} solid quads in jointed groups, its walk and path compositor keyframes') + css + path +
           '.rbs{left:-30px;top:-30px;width:60px;height:60px;border-radius:50%;background:radial-gradient(closest-side,rgb(0 0 0/.5),rgb(0 0 0/0));transform:translateY(-0.5px) rotateX(90deg)}')
    # the copies: the sprite on the same path and timeline (y: the ledge's top)
    sh, skf = sprite(xa, z, xb, z)
    spr = f'<div class="sprites" style="transform:translateY({y}px);--spb:{y}">' + sh + '</div>'
    css += skf
    # (near: the live mesh; far: its sprite on the same timeline; the copies: the sprite)
    return [dict(LodWorld('robot', mid, (xb - xa) / 2 + 30, 100, eye, css, near=LOD_NEAR, full='', far=spr), eye='', full='', lo=''),
            dict(eye='', full='', lo='', css=SPRITE_CSS, eyes='', fulls=spr, los='')]


# ---------------------------------------------------------------------------------------------- animated textures
# Five ways to animate a surface, as wall monitors on the +x wall (the same Rule 110 content, ffmpeg's cellauto):
#   video   a <video autoplay muted loop> as the face (HTML, no script): a video layer, decoded off the main thread
#   webp    an animated WebP background: the face repaints and re-rasters every image frame
#   flip    a compositor flipbook: 8 stacked frames, each shown by a stepped opacity animation (no style, no raster)
#   bgpos   a tall still strip scrolled by animating background-position (main thread: style + repaint each frame)
#   scroll  the same strip scrolled by a transform animation of a child inside the face's overflow clip (compositor)
MON_W, MON_H = 160, 90
MON_CSS = (lbl.group('Wall monitors', 'five ways to animate a texture (props.py "animated textures")') +
    f'.mon{{width:{MON_W}px;height:{MON_H}px;margin:{-MON_H / 2 - 8}px 0 0 {-MON_W / 2 - 8}px;transform-origin:50% 50%;background-color:#061314;'
    '  border:8px solid #262b31;box-shadow:inset 0 0 0 1px #0b0e11}' +
    'video.mon{display:block;object-fit:fill}'
    '.mwebp{background:url(__PROP_r110.webp__) 0 0/100% 100%}'
    '.mflip{background:url(__PROP_r110_flip.png__) 0 0/100% 800%;opacity:0;animation:mflip .533s steps(1) infinite}'
    '@keyframes mflip{0%{opacity:1}12.5%{opacity:0}100%{opacity:0}}'
    + ''.join(f'.mflip.fl{k}{{background-position:0 {k * 100 / 7:.4f}%;animation-delay:{-k * 0.533 / 8:.4f}s}}' for k in range(8)) +
    '.mstill{background:url(__PROP_r110_strip.png__) 0 0/100% 200%}'
    '.mbg{background:url(__PROP_r110_strip.png__) 0 0/100% 200% repeat-y;animation:mbg 6s linear infinite}'
    '@keyframes mbg{to{background-position:0 -200%}}'
    '.mscr{overflow:hidden}'
    '.mscb{position:absolute;left:0;top:0;width:100%;height:400%;display:block;'
    '  background:url(__PROP_r110_strip.png__) 0 0/100% 50% repeat-y;animation:mscr 6s linear infinite;will-change:transform}'
    '@keyframes mscr{to{transform:translateY(-50%)}}'
    f'.mglass{{width:{MON_W}px;height:{MON_H}px;margin:{-MON_H / 2}px 0 0 {-MON_W / 2}px;transform-origin:50% 50%;'
    '  background:linear-gradient(160deg,rgb(255 255 255/.10),rgb(255 255 255/0) 40%),radial-gradient(120% 90% at 50% 50%,rgb(0 0 0/0) 60%,rgb(0 0 0/.45))}')


MON_Y = -170


def monitors(C, kinds, n_each=1, zs=(-330, -150, 30, 210, 390)):
    X = C['WX'] - 1.2
    F = Faces('mb')
    k, parts = 0, []
    for kind in kinds:
        for _ in range(n_each):
            z, y = zs[k % len(zs)], MON_Y - 120 * (k // len(zs))
            k += 1
            # the bezel: a shallow box behind the screen (solid quads)
            bez = ''      # (the bezel is the screen's border: .mon)
            place = f'transform:translate3d({X - 0.8}px,{y}px,{z}px) rotateY(-90deg)'
            if kind == 'video':
                scr = f'<video class="pf mon" style="{place}" src="__PROP_r110.webm__" autoplay muted loop playsinline></video>'
            elif kind == 'webp':
                scr = f'<i class="pf mon mwebp" style="{place}"></i>'
            elif kind == 'flip':
                scr = ''.join(f'<i class="pf mon mflip fl{j}" style="{place}"></i>' for j in range(8))
            elif kind == 'bgpos':
                scr = f'<i class="pf mon mbg" style="{place}"></i>'
            elif kind == 'scroll':
                scr = f'<i class="pf mon mscr" style="{place}"><b class="mscb"></b></i>'
            glass = f'<i class="pf mglass" style="transform:translate3d({X - 1}px,{y}px,{z}px) rotateY(-90deg)"></i>'
            still = f'<i class="pf mon mstill" style="{place}"></i>'
            parts.append(LodWorld(f'mon{k}', (X - 4, y, z), MON_W / 2 + 10, MON_H + 16, bez + scr + (glass if kind == 'video' else ''), '', full=still))
    css = ''.join(F.css) + MON_CSS
    return [dict(p, css='') for p in parts[:-1]] + [dict(parts[-1], css=css)]


# ---------------------------------------------------------------------------------------------- cutouts and fakes
# A cutout is one layer with an alpha image: all its detail is painted, so it costs what one face costs (a raster when
# its scale on the screen changes, one quad to sort and draw), however intricate. Double-sided ones turn
# backface-visibility back on.
def railing(C):
    p = max((q for q in C['PLATS'] if q['bot'] > 0), key=lambda q: q['hx'])
    w, h = 2 * p['hx'], 48
    x0, y0, z = p['x'] - p['hx'], -p['top'] - h, p['z'] + p['hz'] - 3
    css = (lbl.group('Railing', 'one cutout layer, double-sided') +
           f'.rail{{width:{w}px;height:{h}px;background:url(__PROP_railing.png__) 0 0/512px {h}px repeat-x;backface-visibility:visible;'
           f'transform:translate3d({x0}px,{y0}px,{z}px)}}')
    h_ = '<i class="pf rail"></i>'
    return dict(eye=h_, full=h_, lo=h_, css=css)


def plant(C):
    """A potted plant: a lathe pot (solid quads) and three crossed foliage cutouts (double-sided)."""
    X, Z = -C['WX'] + 70, C['WZ'] - 70
    F = Faces('pl')
    F.add([(q, '#a9583a') for q in M.lathe([(30, -58), (36, -54), (36, -48), (31, -46), (24, 0)], 10)])
    F.add([(q, '#3b2a20') for q in M.lathe([(0, -50), (31, -50)], 10)])
    pot = F.take()
    css = (lbl.group('Potted plant', f'a lathe pot ({F.n} solid quads) and three crossed cutouts') + ''.join(F.css) +
           '.leaf{width:170px;height:170px;margin:-170px 0 0 -85px;transform-origin:50% 100%;backface-visibility:visible;'
           '  background:url(__PROP_foliage.png__) 0 0/100% 100%}'
           + ''.join(f'.leaf.lf{k}{{transform:translateY(-44px) rotateY({k * 60}deg)}}' for k in range(3)))
    return Lod('plant', X, 0, Z, 88, 215, pot + ''.join(f'<i class="pf leaf lf{k}"></i>' for k in range(3)), css)


def decals(C):
    """Decals: one layer each, just off its surface: hazard stripes on the floor before the step, a stencil on the
    left wall."""
    st = min(C['PLATS'], key=lambda q: q['top'])          # (the lab's step: the lowest block)
    css = (lbl.group('Decals', 'one cutout layer each, 0.3 px off its surface (a portal, 0.6 off, stays in front)') +
           f'.hz{{width:{2 * st["hx"] + 20}px;height:24px;background:url(__PROP_hazard.png__) 0 0/auto 100% repeat-x;'
           f'transform:translate3d({st["x"] - st["hx"] - 10}px,-0.5px,{st["z"] + st["hz"] + 2}px) rotateX(90deg)}}'
           f'.hz2{{transform:translate3d({st["x"] + st["hx"] + 26}px,-0.5px,{st["z"] - st["hz"] - 10}px) rotateX(90deg) rotateZ(90deg);'
           f'width:{2 * st["hz"] + 20}px}}'
           f'.stc{{width:300px;height:94px;margin:-47px 0 0 -150px;transform-origin:50% 50%;background:url(__PROP_stencil.png__) 0 0/100% 100%;'
           f'transform:translate3d({-C["WX"] + 0.3}px,-215px,{-250}px) rotateY(90deg)}}')
    h = '<i class="pf hz"></i><i class="pf hz hz2"></i><i class="pf stc"></i>'
    return dict(eye=h, full=h, lo=h, css=css)


def wallfan(C):
    """A wall fan unit on the left wall: a frame (solid quads), a dark back, blades turning on the compositor, and a
    grille cutout in front. The blades show between the grille's wires: depth from real parallax, not paint."""
    X, Y, Z, R = -C['WX'], -200, 300, 56
    F = Faces('wf')
    t, d = 10, 22                      # frame thickness, depth out of the wall
    fr = '#4b535d'
    F.add([(q, fr) for q in M.box((X, Y - R - t, Z - R - t), (X + d, Y - R, Z + R + t))])
    F.add([(q, fr) for q in M.box((X, Y + R, Z - R - t), (X + d, Y + R + t, Z + R + t))])
    F.add([(q, fr) for q in M.box((X, Y - R, Z - R - t), (X + d, Y + R, Z - R))])
    F.add([(q, fr) for q in M.box((X, Y - R, Z + R), (X + d, Y + R, Z + R + t))])
    frame = F.take()
    nfr = F.n
    for k in range(5):
        a = 2 * math.pi * k / 5
        ca, sa = math.cos(a), math.sin(a)
        P = lambda r, w: (8, r * ca - w * sa, r * sa + w * ca)
        F.add([([P(8, -10), P(50, -16), P(50, 16), P(8, 10)], '#8c96a1')])
    blades = F.take()
    css = (lbl.group('Wall fan', f'a frame and blades ({F.n} solid quads), the blades turned on the compositor; a grille cutout') + ''.join(F.css) +
           f'.wfb{{transform:translate3d({X}px,{Y}px,{Z}px);animation:wfspin .7s linear infinite}}'
           f'@keyframes wfspin{{from{{transform:translate3d({X}px,{Y}px,{Z}px) rotateX(0deg)}}to{{transform:translate3d({X}px,{Y}px,{Z}px) rotateX(360deg)}}}}'
           f'.wfback{{width:{2 * R}px;height:{2 * R}px;margin:{-R}px 0 0 {-R}px;transform-origin:50% 50%;background:#101317;'
           f'transform:translate3d({X + 0.8}px,{Y}px,{Z}px) rotateY(90deg)}}'
           f'.wfg{{width:{2 * R}px;height:{2 * R}px;margin:{-R}px 0 0 {-R}px;transform-origin:50% 50%;background:url(__PROP_grille.png__) 0 0/100% 100%;'
           f'backface-visibility:visible;transform:translate3d({X + d - 4}px,{Y}px,{Z}px) rotateY(90deg)}}')
    h = frame + '<i class="pf wfback"></i>' + f'<div class="pg wfb">{blades}</div>' + '<i class="pf wfg"></i>'
    # (the copies: the back and the grille, two layers for its 31)
    return LodWorld('wallfan', (X + 11, Y, Z), R + 20, 2 * R + 20, h, css, full='<i class="pf wfback"></i><i class="pf wfg"></i>')


def banner(C):
    """A banner hanging from the ceiling, rippling: NB strips, each nested in the one above it and hinged at its top
    edge, swaying by a compositor animation whose phase lags down the chain (a travelling wave). No style per frame."""
    NB, W, H = 10, 128, 320
    hs = H / NB
    X, Z = -C['WX'] + 110, -120
    css = [lbl.group('Banner', f'{NB} hinged strips, a phase-lagged compositor sway: fake cloth')]
    css.append(f'.bn{{width:{W}px;height:{hs + 0.6}px;background:url(__PROP_banner.png__) 0 0/{W}px {H}px no-repeat;backface-visibility:visible;'
               f'transform-style:preserve-3d;transform-origin:50% 0;animation:bnsw 3.2s ease-in-out infinite alternate}}')
    css.append('@keyframes bnsw{from{transform:translateY(var(--o)) rotateX(-5deg) rotateY(-2deg)}to{transform:translateY(var(--o)) rotateX(5deg) rotateY(2deg)}}')
    for k in range(NB):
        css.append(f'.bn.bk{k}{{--o:{0 if k == 0 else hs}px;background-position:0 {-k * hs}px;animation-delay:{-k * 0.32:.2f}s}}')
    inner = ''
    for k in reversed(range(NB)):
        inner = f'<i class="pf bn bk{k}">{inner}</i>'
    h = (f'<div class="pg" style="transform:translate3d({X - W / 2}px,{-C["CEIL"] + 10}px,{Z}px)">{inner}</div>'
         f'<i class="pf" style="width:{W + 24}px;height:6px;background:#2a2f36;transform:translate3d({X - W / 2 - 12}px,{-C["CEIL"] + 6}px,{Z}px)"></i>')
    flat = (f'<i class="pf bnflat" style="transform:translate3d({X - W / 2}px,{-C["CEIL"] + 10}px,{Z}px)"></i>')
    css.append(f'.bnflat{{width:{W}px;height:{H}px;background:url(__PROP_banner.png__) 0 0/100% 100%;backface-visibility:visible}}')
    return dict(eye=h, full=flat, lo=flat, css=''.join(css))


def holo_slices(C):
    """A hologram over the block: 12 horizontal slices of a torus around a sphere (one alpha image each), stacked:
    a volume from any angle but edge-on. The stack turns and the slices flicker, all on the compositor. A lathe
    projector under it."""
    b = max(C['PLATS'], key=lambda q: q['top'] if q['bot'] == 0 else -1)      # (the lab's block: the tallest on the floor)
    X, Y, Z = b['x'], -b['top'], b['z']
    F = Faces('ho')
    F.add([(q, '#39414b') for q in M.lathe([(22, -14), (30, -6), (30, 0)], 6)])
    F.add([(q, ('#33f5e2', 0.8)) for q in M.lathe([(0, -14), (22, -14)], 6)])
    base = F.take()
    NS, SZ = 8, 150
    css = [lbl.group('Hologram', f'{NS} stacked slices (volumetric), turning and flickering on the compositor; a lathe projector ({F.n} solid quads)'), ''.join(F.css)]
    css.append(f'.hsl{{width:{SZ}px;height:{SZ}px;margin:{-SZ / 2}px 0 0 {-SZ / 2}px;transform-origin:50% 50%;backface-visibility:visible;'
               f'background:url(__PROP_holo.png__) 0 0/100% {NS * 100}%;animation:hflk 2.3s steps(1) infinite}}')
    css.append('@keyframes hflk{0%{opacity:.9}37%{opacity:.55}40%{opacity:.95}71%{opacity:.75}74%{opacity:.9}}')
    for k in range(NS):
        y = -30 - SZ * 0.5 - (SZ * 0.76) * (k / (NS - 1) - 0.5)
        css.append(f'.hsl.hk{k}{{background-position:0 {k * 100 / (NS - 1):.3f}%;transform:translateY({y:.1f}px) rotateX(90deg);animation-delay:{-k * 0.19:.2f}s}}')
    css.append(f'.hst{{animation:hspin 12s linear infinite}}@keyframes hspin{{to{{transform:rotateY(360deg)}}}}')
    # the beam: two crossed planes from the projector up to the lowest slice, never through a slice (a plane that
    # cuts another is split by it in the 3D sort, both ways: three cones through eight slices drew ~210 more quads a
    # frame than the whole rest of the props)
    lo_y = -30 - SZ * 0.5 + (SZ * 0.76) * 0.5            # (the lowest slice's height)
    bh = -lo_y - 16
    css.append(f'.hcone{{width:70px;height:{bh:.0f}px;margin:{-bh - 14:.0f}px 0 0 -35px;transform-origin:50% 100%;backface-visibility:visible;'
               'background:linear-gradient(to top,rgb(80 255 240/.30),rgb(80 255 240/.05));clip-path:polygon(38% 100%,62% 100%,100% 0,0 0)}'
               + ''.join(f'.hcone.hc{k}{{transform:rotateY({k * 90 + 45}deg)}}' for k in range(2)))
    stack = '<div class="pg hst">' + ''.join(f'<i class="pf hsl hk{k}"></i>' for k in range(NS)) + '</div>'
    stack_lo = '<div class="pg hst">' + ''.join(f'<i class="pf hsl hk{k}"></i>' for k in range(1, NS, 2)) + '</div>'
    cone = ''.join(f'<i class="pf hcone hc{k}"></i>' for k in range(2))
    # (the copies: the slices alone; the light copies nothing)
    if os.environ.get('HOLO_ATLAS'):      # (experiments/visuals/holoatlas.py: the stack alone, at the local origin)
        return dict(atlas=base + cone + stack, css=''.join(css))
    return Lod('holo_slices', X, Y, Z, SZ / 2, SZ + 40, base + cone + stack, ''.join(css), near=1e5, full=stack_lo)


def dust(C, n=16):
    """Dust motes: tiny glowing layers, each drifting on its own compositor loop, painted last. (Tried: particle
    sheets, a dozen dots painted on each of 3 big planes turning in the room: 3 layers instead of 28, but each big
    plane is cut by the plane of every polygon painted before it in the 3D sort, ~150 more quads a frame with the
    other props in; a 3-px mote straddles almost nothing.)"""
    r = random.Random(5)
    css = [lbl.group('Dust motes', f'{n} tiny layers, each drifting on a compositor loop, painted last')]
    css.append('.mote{width:3px;height:3px;border-radius:50%;background:rgb(255 248 230/.8);box-shadow:0 0 3px rgb(255 240 200/.6)}')
    h = []
    for k in range(n):
        x, y, z = r.uniform(-160, 160), r.uniform(-400, -80), r.uniform(-40, 280)
        dx, dy, dz = r.uniform(-30, 30), r.uniform(-50, 20), r.uniform(-30, 30)
        T = r.uniform(7, 14)
        css.append(f'@keyframes mo{k}{{from{{transform:translate3d({x:.0f}px,{y:.0f}px,{z:.0f}px)}}to{{transform:translate3d({x + dx:.0f}px,{y + dy:.0f}px,{z + dz:.0f}px)}}}}'
                   f'.mote.mo{k}{{animation:mo{k} {T:.1f}s ease-in-out {-r.uniform(0, T):.1f}s infinite alternate}}')
        h.append(f'<i class="pf mote mo{k}"></i>')
    return dict(eye='', full='', lo='', css=''.join(css), last=''.join(h))


HOLO_N, HOLO_W, HOLO_H = 16, 170, 230
HOLO_TOP = 170          # the top view's size (holotop.py): the slices are 150 across
HOLO_CY = -105          # the slice stack's centre above the block's top (holo_slices: -30 - SZ / 2)


def holo(C):
    """The hologram baked: the slice stack (holo_slices: 8 mid-air planes, which the 3D sort split into ~200 pieces
    against everything painted before them) rendered at HOLO_N turns into an atlas (experiments/visuals/holoatlas.py),
    shown on one billboard that steps through it: one layer and one restyle a frame, the flicker on the compositor.
    The projector under it stays a small mesh (flat on the block's top)."""
    b = max(C['PLATS'], key=lambda q: q['top'] if q['bot'] == 0 else -1)
    X, Y, Z = b['x'], -b['top'], b['z']
    F = Faces('ho')
    F.add([(q, '#39414b') for q in M.lathe([(22, -14), (30, -6), (30, 0)], 6)])
    F.add([(q, ('#33f5e2', 0.8)) for q in M.lathe([(0, -14), (22, -14)], 6)])
    base = F.take()
    cy = Y + HOLO_CY          # (the stack's centre: where the eye's elevation is measured from)
    # the eye's elevation over the stack's centre (--hoa: up positive), and how far the view has turned from the side to
    # the top (--hte: 0 below 40 degrees, 1 above 60): the billboard fades out and the top view (holotop.py) in. A
    # billboard can't show the stack from above (it was edge-on, then a tilted side view), and straight above its
    # turn to the eye (atan2 of two near-zero offsets) spun on every step
    EYE_I = '--vex:inherit;--vey:inherit;--vez:inherit;--lx:inherit;--lz:inherit;'
    elev = (f'--hoa:atan2(calc({M.fmt(cy)} - var(--vey)), hypot(calc(var(--vex) - var(--lx)), calc(var(--vez) - var(--lz))));'
            '--hte:clamp(0, (abs(var(--hoa)) - 40deg) / 20deg, 1);')
    css = (lbl.group('Hologram (baked)', f'a billboard stepping through {HOLO_N} pre-rendered turns of the slice stack, cross-faded to a top '
                     f'view as the eye looks down (or up) on it; a projector ({F.n} solid quads)') +
           "@property --hoa{syntax:'<angle>';inherits:false;initial-value:0deg}@property --hte{syntax:'<number>';inherits:false;initial-value:0}" +
           ''.join(F.css) +
           f'.hobb{{position:absolute;display:block;left:{-HOLO_W / 2}px;top:{-HOLO_H + 12}px;width:{HOLO_W}px;height:{HOLO_H}px;transform-origin:50% 100%;'
           f'  {EYE_I}{elev}opacity:calc(1 - var(--hte));'
           # (turned to the eye, tilted towards its elevation up to 40 degrees, past which it fades)
           '  transform:rotateY(atan2(calc(var(--vex) - var(--lx)), calc(var(--vez) - var(--lz)))) rotateX(clamp(-40deg, var(--hoa), 40deg));'
           f'  background:url(__PROP_holo_turn.webp__) 0 0/100% {HOLO_N * 100}% no-repeat;'
           f'  animation:hoturn 12s steps({HOLO_N}) infinite,hoflk 2.3s steps(1) infinite}}'
           f'@keyframes hoturn{{to{{background-position-y:{HOLO_N * 100 / (HOLO_N - 1):.4f}%}}}}'
           # (the flicker on filter: opacity is the fade's)
           '@keyframes hoflk{0%{filter:brightness(1)}37%{filter:brightness(.63)}40%{filter:brightness(1.05)}71%{filter:brightness(.84)}74%{filter:brightness(1)}}'
           # the top view: one horizontal plane at the stack's centre, turning with it on the compositor (the baked turns
           # go the same way), double-sided (from below too)
           f'.hotop{{position:absolute;display:block;left:{-HOLO_TOP / 2}px;top:{-HOLO_TOP / 2}px;width:{HOLO_TOP}px;height:{HOLO_TOP}px;transform-origin:50% 50%;'
           f'  backface-visibility:visible;{EYE_I}{elev}opacity:var(--hte);will-change:transform;'
           f'  background:url(__PROP_holo_top.webp__) 0 0/100% 100% no-repeat;animation:hotop 12s linear infinite,hoflk 2.3s steps(1) infinite}}'
           f'@keyframes hotop{{from{{transform:translateY({HOLO_CY}px) rotateY(0deg) rotateX(90deg)}}to{{transform:translateY({HOLO_CY}px) rotateY(360deg) rotateX(90deg)}}}}')
    # (a Lod for its eye: the billboard reads the eye through the wrapper, which carries --lx, --lz; the copies too)
    hh = '<i class="hobb"></i><i class="hotop"></i>'
    return Lod('holo', X, Y, Z, HOLO_W / 2, HOLO_H + 20, base + hh, css, near=1e5, full=hh, full_eye=True)


PROPS = {'reactor': reactor, 'holo_slices': holo_slices, 'fan': fan, 'sprites': sprites, 'robot3d': robot3d,
         'railing': railing, 'plant': plant, 'decals': decals, 'wallfan': wallfan, 'banner': banner, 'holo': holo, 'dust': dust,
         'monitors5': lambda C: monitors(C, ['video', 'webp', 'flip', 'bgpos', 'scroll']),
         'monitors': lambda C: monitors(C, [k for k, _ in MONS], 1, [z for _, z in MONS])}
for _k in ('video', 'webp', 'flip', 'bgpos', 'scroll'):
    PROPS['mon_' + _k] = (lambda k: lambda C: monitors(C, [k], 3))(_k)
# The set `all` builds (2026-12-15, the user's picks): no reactor, fans, plant, banner or dust (still buildable by name),
# and of the five monitors the two by the start, both the compositor-scrolled strip (MONS: kind, z)
MONS = (('scroll', 210), ('scroll', 390))     # (210 was bgpos: the same strip and speed, at main-thread cost)
ALL = ['sprites', 'robot3d', 'railing', 'decals', 'holo', 'monitors']
ALL0 = ['reactor', 'fan', 'sprites', 'robot3d', 'railing', 'plant', 'decals', 'wallfan', 'banner', 'holo', 'dust', 'monitors5']    # (the first set: README's numbers)


def names_of(names):
    return [n for n in (names.split(',') if names not in ('all', 'all0') else ALL if names == 'all' else ALL0) if n]


# ---------------------------------------------------------------------------------------------- what props block
# gen.py asks before it builds the solver (physics()): the colliders, blocks the solver treats as platforms but nothing
# draws (hidden: level.drawn() skips them, bake.py and the shade never see them), appended after the level's blocks;
# the covers, footprints on the room's surfaces a portal slides off (the rift gun's OBST: the nearest free edge, else
# blocked); and the block tops a prop stands on, which then take no portal (a shot there is blocked).
def _railing_box(C):
    p = max((q for q in C['PLATS'] if q['bot'] > 0), key=lambda q: q['hx'])       # (railing(): the ledge's front edge)
    # (12 thick, from the ledge's front face back, as tall as the cutout: a body meets it before its centre gets near)
    return dict(x=p['x'], z=p['z'] + p['hz'] - 6, hx=p['hx'], hz=6, top=p['top'] + 48, bot=p['top'], hidden=True)


def physics(C, names):
    out = dict(colliders=[], covers=[], notops=[])
    for n in names_of(names):
        if n == 'railing':
            out['colliders'].append(_railing_box(C))
        elif n in ('holo', 'holo_slices'):
            b = max(C['PLATS'], key=lambda q: q['top'] if q['bot'] == 0 else -1)    # (holo(): the block's top)
            out['notops'].append(C['PLATS'].index(b))
        elif n == 'monitors' or n == 'monitors5' or n.startswith('mon_'):
            zs = [z for _, z in MONS] if n == 'monitors' else [-330, -150, 30] if n.startswith('mon_') else [-330, 390]
            hw, hh = MON_W / 2 + 8, MON_H / 2 + 8         # (the screen and its bezel)
            # (one footprint for the row, on the wall at +x (surface 4: u = z, v = y): two overlapping grown footprints
            # would push a portal from one into the other)
            out['covers'].append((4, 2, 1, min(zs) - hw, max(zs) + hw, MON_Y - hh, MON_Y + hh))
    return out


def build(C, names):
    LODS.clear()
    names = names_of(names)
    parts = []
    for n in names:
        r = PROPS[n](C)
        parts += r if isinstance(r, list) else [r]
    if not parts:
        return dict(eye='', full='', lo='', css='')
    lods = [p['lod'] for p in parts if 'lod' in p]
    # (static props in .props, which inherits nothing; eye-dependent ones (sprites, the Lods) in their own containers,
    # which take the eye with an explicit inherit, as .discs does)
    wrap = lambda k: ('<div class="props">' + ''.join(p[k] for p in parts) + '</div>' if any(p[k] for p in parts) else '') + ''.join(p.get(k + 's', '') for p in parts)
    css = [BASE_CSS]
    for p in parts:
        css.append(p['css'].replace(SPRITE_CSS, ''))
    if any(SPRITE_CSS in p['css'] for p in parts):
        css.append(SPRITE_CSS)
    eye_l, full_l, full_s, lo_s = [], [], [], []
    if lods:
        css.append(LOD_CSS)
        if os.environ.get('LODOFF') == '1':           # (to measure: every Lod's mesh, always, never culled)
            css.append('.plod>.lod.lod{--lm:1;--lsv:0}')
        for k, d in enumerate(lods):
            imp = d['near'] < 1e4 and not d['far'] and os.path.exists(os.path.join(ASSETS, imp_name(d['name']))) and os.environ.get('IMP') != '0'
            w = 2 * d['r']
            near = d['near'] if (imp or d['far']) else 1e5          # (no impostor: the mesh at any distance, culled out of view)
            css.append(f'.lod.lk{k}{{--lx:{d["x"]};--ly:{d["cy"]};--lz:{d["z"]};--lr:{d["r"]};--lnd:{near};transform:translate3d({d["x"]}px,{d["y"]}px,{d["z"]}px)}}')
            if imp:
                css.append(f'.lod.lk{k}>.ls{{left:{-w / 2}px;top:{-d["h"]}px;width:{w}px;height:{d["h"]}px;background-image:url(__PROP_{imp_name(d["name"])}__)}}')
            ls = '<i class="ls"></i>' if imp else f'<div class="lf">{d["far"]}</div>' if d['far'] else ''
            eye_l.append(f'<div class="lod lk{k}"><div class="lm">{d["mesh"]}</div>{ls}</div>')
            # (the copies: what the prop says, else the impostor, else the mesh; at its place, never culled)
            if d['full'] and d['full_eye']:
                full_l.append(f'<div class="lod lk{k}">{d["full"]}</div>')
            elif d['full'] is not None:
                full_s.append(at(d['x'], d['y'], d['z'], d['full']) if d['full'] else '')
            elif imp:
                full_l.append(f'<div class="lod lk{k}">{ls}</div>')
            else:
                full_s.append(at(d['x'], d['y'], d['z'], d['mesh']))
            lo_s.append(at(d['x'], d['y'], d['z'], d['lo']) if d['lo'] else '')
    pl = lambda L: f'<div class="plod">{"".join(L)}</div>' if L else ''
    sub = lambda t: re.sub(r'__PROP_([\w.]+)__', lambda m: uri(m.group(1)), t)
    # the quality presets (ui.css "Quality presets"): min draws no props; low drops the eye-tracking sprites and the
    # dust, and pauses the props' compositor animations (a still scene then draws no frames for them)
    # The eye's windows are culled off screen (content-visibility: hidden on .win, gen.py --wof): a copy in a window
    # culled at load wasn't styled, so its animations (the robots' patrols and walks, the monitors, the hologram) began
    # when the window first showed, out of step with the eye's (the robots seen through it walked elsewhere). Each eye
    # window is kept visible for the page's first 0.15 s (--pboot, animated on its portal, read by the window), so every
    # copy's animations start with the page's; hidden later, they keep their start times.
    css.append(lbl.group('Props in the portals\' copies: start with the page') +
               "@property --pboot{syntax:'<integer>';inherits:false;initial-value:0}"
               '@keyframes pboot{from{--pboot:1}to{--pboot:1}}'
               '.cam>.pt{animation:pboot .15s linear}'
               '.cam>.pt>.win{--pboot:inherit;content-visibility:if(style(--pboot: 1): visible; style(--wof: 1): hidden; else: visible)}')
    css.append(lbl.group('Props in the quality presets') +
               '#qmin:checked~#app .props,#qmin:checked~#app .plod,#qmin:checked~#app .sprites{display:none}'
               '#qlo:checked~#app .sprites,#qlo:checked~#app .mote{display:none}'
               '#qlo:checked~#app .pg,#qlo:checked~#app .pf{animation-play-state:paused}')
    out = '\n'.join(css)
    sp = lambda L: f'<div class="props">{"".join(L)}</div>' if any(L) else ''
    # (order matters: cc's 3D sort is a BSP tree built in paint order, each polygon splitting every later one that
    # straddles its plane. The Lods first (mostly small, convex), then the static props, then the sprites, and last
    # what turns big planes through the room (the dust sheets): painted last, a plane splits nothing)
    last = ''.join(p.get('last', '') for p in parts)
    eye = pl(eye_l) + wrap('eye') + (f'<div class="props">{last}</div>' if last else '')
    return dict(eye=sub(eye), full=sub(pl(full_l) + sp(full_s) + wrap('full')), lo=sub(sp(lo_s) + wrap('lo')), css=sub(out))
