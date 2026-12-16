"""robot.py: a jointed box robot (props.py's patrol robot and its sprite atlas, experiments/visuals/spritesheet.js).

Model space: CSS px, y down, the feet on y 0, facing +z (its front). Every part is a box (convex: it never splits
itself in the 3D sort) in its joint's frame; joints nest (hip > thigh > shin > foot; torso > shoulder > forearm; head).
pose(phase) gives each joint's rotation for a walk cycle; css_keyframes() gives the same cycle as CSS animations of the
joints' transforms (compositor-only: no style per frame).
"""
import math
import mesh as M

BODY, DARK, JOINT, VISOR = '#e8b83c', '#3b4149', '#9aa3ad', ('#33f5e2', 0.9)

# joints: name -> (parent, offset from the parent's origin, axis 'x' (pitch) or None)
JOINTS = {
    'root':   (None, (0, 0, 0), None),
    'hips':   ('root', (0, -40, 0), None),
    'thighL': ('hips', (-9, 0, 0), 'x'), 'shinL': ('thighL', (0, 18, 0), 'x'), 'footL': ('shinL', (0, 20, 0), 'x'),
    'thighR': ('hips', (9, 0, 0), 'x'), 'shinR': ('thighR', (0, 18, 0), 'x'), 'footR': ('shinR', (0, 20, 0), 'x'),
    'torso':  ('hips', (0, -2, 0), None),
    'head':   ('torso', (0, -30, 0), None),
    'armL':   ('torso', (-17, -26, 0), 'x'), 'foreL': ('armL', (0, 16, 0), 'x'),
    'armR':   ('torso', (17, -26, 0), 'x'), 'foreR': ('armR', (0, 16, 0), 'x'),
}

def B(x0, y0, z0, x1, y1, z1):
    return M.box((x0, y0, z0), (x1, y1, z1))

# parts: joint -> [(boxes, colour)]
PARTS = {
    'hips':   [(B(-13, -5, -7, 13, 4, 7), DARK)],
    'thighL': [(B(-5, 0, -5, 5, 18, 5), JOINT)], 'shinL': [(B(-5.5, 0, -6, 5.5, 20, 6), BODY)], 'footL': [(B(-6, -2, -6, 6, 2, 11), DARK)],
    'thighR': [(B(-5, 0, -5, 5, 18, 5), JOINT)], 'shinR': [(B(-5.5, 0, -6, 5.5, 20, 6), BODY)], 'footR': [(B(-6, -2, -6, 6, 2, 11), DARK)],
    'torso':  [(B(-15, -30, -9, 15, -4, 10), BODY), (B(-10, -26, 10, 10, -12, 12), DARK)],
    'head':   [(B(-9, -16, -8, 9, 0, 9), BODY), (B(-7, -11, 9, 7, -6, 10.5), VISOR), (B(-1, -24, -1, 1, -16, 1), DARK)],
    'armL':   [(B(-4.5, -3, -4.5, 4.5, 16, 4.5), JOINT)], 'foreL': [(B(-5, 0, -5, 5, 17, 5), BODY)],
    'armR':   [(B(-4.5, -3, -4.5, 4.5, 16, 4.5), JOINT)], 'foreR': [(B(-5, 0, -5, 5, 17, 5), BODY)],
}

# The walk, built from the feet (2026-12-16): the feet are set down STRIDE apart and a planted foot never moves; the
# hips are carried by the planted leg, vaulting over its foot on a near-straight leg (STANCE of its full length:
# highest over the foot, slower there, faster between steps); each leg's thigh and knee are solved (two-link IK) to
# reach its foot from the hips; a lifted foot eases from its old spot to its next one (no speed at either end), LIFT
# high at mid-swing. Each foot is planted for half of a CYCLE s, the left from phase 0, the right from 0.5, so the body
# covers 2 STRIDE a cycle: SPEED on average (props.py paces the patrols at it). pose() gives the joints relative to the
# image origin N(ph), the average path (the patrol's position, or a sprite frame's); the hips' offset from it is
# 'fwd' (z) and 'bob' (y). (Until 2026-12-16 the body slid along at SPEED with the legs swinging under it, and before
# that the knee bent on the backward sweep: a moonwalk.)
THIGH, SHIN, FOOTH = 18.0, 20.0, 2.0     # hip to knee, knee to ankle, ankle to sole (JOINTS, PARTS): the hips stand LEG high
LEG = THIGH + SHIN + FOOTH
CYCLE = 0.9                     # s
STRIDE = 35.1                   # px from one footfall to the next
SPEED = 2 * STRIDE / CYCLE      # 78 px/s
STANCE = 0.97                   # the planted leg's reach (hip to ankle), of THIGH + SHIN
VAULT = 0.045                   # how much slower the hips go over the planted foot (and faster between)
LIFT = 8.0                      # px, the lifted foot's height mid-swing
FRAMES = 16                     # the sprite atlas's walk frames a cycle (atlas.py; props.py steps the patrols with them)
KF = 32                         # the live robot's keyframes a cycle


def _ease(v):
    return (1 - math.cos(math.pi * v)) / 2


def gait(ph):
    """the walk at phase ph in [0, 1), in a frame where the left foot is planted at 0 for the first half: the hips (z,
    height), each foot (z, height), and the image origin N (the average path)"""
    S = STRIDE
    over = lambda w: S * (w - 0.5) + VAULT * S * math.sin(2 * math.pi * w)     # the hips past the planted foot
    if ph < 0.5:
        w = ph / 0.5
        hz, plant = over(w), 0.0
        L, R = (0.0, 0.0), (-S + 2 * S * _ease(w), LIFT * math.sin(math.pi * w))
    else:
        w = (ph - 0.5) / 0.5
        hz, plant = S + over(w), S
        L, R = (2 * S * _ease(w), LIFT * math.sin(math.pi * w)), (S, 0.0)
    reach = STANCE * (THIGH + SHIN)
    hy = FOOTH + math.sqrt(reach * reach - (hz - plant) ** 2)
    return dict(hip=(hz, hy), L=L, R=R, N=2 * S * ph - S / 2)


def _ik(dz, drop):
    """thigh and shin pitch (degrees, forward +) that put the ankle dz ahead of the hip and drop below it (the knee
    bends forward: the shin pitches back)"""
    r = min(math.hypot(dz, drop), THIGH + SHIN - 0.01)
    bend = math.acos(max(-1.0, min(1.0, (r * r - THIGH * THIGH - SHIN * SHIN) / (2 * THIGH * SHIN))))
    thigh = math.atan2(dz, drop) + math.atan2(SHIN * math.sin(bend), THIGH + SHIN * math.cos(bend))
    return math.degrees(thigh), -math.degrees(bend)


def pose(ph):
    """Joint pitch (degrees) at walk phase ph in [0, 1); positive pitches a limb forward (towards +z). fwd, bob: the
    hips' offset (px) from the image origin along z and down (y), from where JOINTS puts them (LEG high)."""
    G = gait(ph % 1)
    hz, hy = G['hip']
    tl, kl = _ik(G['L'][0] - hz, hy - G['L'][1] - FOOTH)
    tr, kr = _ik(G['R'][0] - hz, hy - G['R'][1] - FOOTH)
    # (the ankles keep the feet flat: a foot planted is all on the floor, not rocking on a corner as the leg turns)
    return {
        'thighL': tl, 'shinL': kl, 'footL': -(tl + kl), 'thighR': tr, 'shinR': kr, 'footR': -(tr + kr),
        'armL': -0.85 * tl, 'foreL': 22 + 0.3 * tl, 'armR': -0.85 * tr, 'foreR': 22 + 0.3 * tr,
        'fwd': hz - G['N'], 'bob': LEG - hy,
    }


def rx(deg):
    # CSS rotateX(a) with y down: positive a tips +y toward +z? rotateX(a): y' = y cos - z sin, z' = y sin + z cos.
    # A leg hanging along +y pitched forward (towards +z) needs z' > 0: rotateX(+a).
    return f'rotateX({deg:.2f}deg)'


def html_css(pre, faces_cls, live=True, cycle=CYCLE):
    """The robot as nested joint divs with its faces (props.Faces-like collector `faces_cls(pre)`); with `live`, CSS
    keyframes animate each joint's transform (compositor). Returns (html, css)."""
    F = faces_cls(pre)
    css, kids = [], {}
    for j, (par, off, ax) in JOINTS.items():
        kids.setdefault(par, []).append(j)
    def node(j):
        par, off, ax = JOINTS[j]
        inner = ''
        for boxes, col in PARTS.get(j, []):
            F.add([(p, col) for p in boxes])
            inner += F.take()
        inner += ''.join(node(k) for k in kids.get(j, []))
        base = f'translate3d({off[0]}px,{off[1]}px,{off[2]}px)'
        css.append(f'.{pre}-{j}{{transform:{base}}}')
        if live and ax:
            frames = [(k / KF, pose(k / KF)[j]) for k in range(KF + 1)]
            kf = ''.join(f'{t * 100:.1f}%{{transform:{base} {rx(v)}}}' for t, v in frames)
            css.append(f'@keyframes {pre}{j}{{{kf}}}.{pre}-{j}{{animation:{pre}{j} {cycle}s linear infinite}}')
        if live and j == 'hips':
            kf = ''.join(f'{k * 100 / KF:.2f}%{{transform:{base} translate3d(0,{pose(k / KF)["bob"]:.2f}px,{pose(k / KF)["fwd"]:.2f}px)}}' for k in range(KF + 1))
            css.append(f'@keyframes {pre}bob{{{kf}}}.{pre}-hips{{animation:{pre}bob {cycle}s linear infinite}}')
        return f'<div class="pg {pre}-{j}">{inner}</div>'
    h = node('root')
    return h, ''.join(F.css) + ''.join(css), F.n


def posed_html_css(pre, faces_cls, ph):
    """A still pose (for the sprite atlas): the joints' transforms fixed at phase ph."""
    F = faces_cls(pre)
    css, kids = [], {}
    for j, (par, off, ax) in JOINTS.items():
        kids.setdefault(par, []).append(j)
    P = pose(ph)
    def node(j):
        par, off, ax = JOINTS[j]
        inner = ''
        for boxes, col in PARTS.get(j, []):
            F.add([(p, col) for p in boxes])
            inner += F.take()
        inner += ''.join(node(k) for k in kids.get(j, []))
        hips = j == 'hips'
        t = f'translate3d({off[0]}px,{off[1] + (P["bob"] if hips else 0)}px,{off[2] + (P["fwd"] if hips else 0)}px)' + (f' {rx(P[j])}' if ax else '')
        return f'<div class="pg" style="transform:{t}">{inner}</div>'
    return node('root'), ''.join(F.css), F.n
