"""robot.py: a jointed box robot (props.py's patrol robot and its sprite atlas, experiments/visuals/spritesheet.js).

Model space: CSS px, y down, the feet on y 0, facing +z (its front). Every part is a box (convex: it never splits
itself in the 3D sort) in its joint's frame; joints nest (hip > thigh > shin; torso > shoulder > forearm; head).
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
    'thighL': ('hips', (-9, 0, 0), 'x'), 'shinL': ('thighL', (0, 18, 0), 'x'),
    'thighR': ('hips', (9, 0, 0), 'x'), 'shinR': ('thighR', (0, 18, 0), 'x'),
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
    'thighL': [(B(-5, 0, -5, 5, 18, 5), JOINT)], 'shinL': [(B(-5.5, 0, -6, 5.5, 20, 6), BODY), (B(-6, 18, -6, 6, 22, 11), DARK)],
    'thighR': [(B(-5, 0, -5, 5, 18, 5), JOINT)], 'shinR': [(B(-5.5, 0, -6, 5.5, 20, 6), BODY), (B(-6, 18, -6, 6, 22, 11), DARK)],
    'torso':  [(B(-15, -30, -9, 15, -4, 10), BODY), (B(-10, -26, 10, 10, -12, 12), DARK)],
    'head':   [(B(-9, -16, -8, 9, 0, 9), BODY), (B(-7, -11, 9, 7, -6, 10.5), VISOR), (B(-1, -24, -1, 1, -16, 1), DARK)],
    'armL':   [(B(-4.5, -3, -4.5, 4.5, 16, 4.5), JOINT)], 'foreL': [(B(-5, 0, -5, 5, 17, 5), BODY)],
    'armR':   [(B(-4.5, -3, -4.5, 4.5, 16, 4.5), JOINT)], 'foreR': [(B(-5, 0, -5, 5, 17, 5), BODY)],
}

# The walk: a cycle of CYCLE s, each leg on the ground for half of it, the left from phase 0, the right from 0.5. A
# planted foot moves back under the hips at a constant speed, STRIDE in half a cycle, its leg straight; so the body
# walks at SPEED with the foot still on the floor (props.py paces the patrols at SPEED). The hips ride at the planted
# leg's height (highest over the foot, lower at the ends of the step). The lifted leg swings forward with its knee bent.
# (Until 2026-12-16 the thighs swung as a sine and the knee bent on the backward sweep: the planted foot slid forward,
# a moonwalk.)
LEG = 40.0                      # hip to sole: thigh 18 + shin and foot 22, the hips' height (JOINTS)
CYCLE = 0.9                     # s
STRIDE = 35.1                   # px a step
SPEED = STRIDE / (CYCLE / 2)    # 78 px/s
THMAX = math.degrees(math.asin(STRIDE / 2 / LEG))     # the thigh's pitch at either end of a step (26 degrees)
KNEE = 58.0                     # the knee's bend at mid-swing (degrees)
KF = 16                         # the live robot's keyframes a cycle (the atlas has its own frame count)


def _leg(u):
    """one leg at its own phase u in [0, 1) (0: the foot sets down ahead): (thigh pitch, shin pitch, planted)"""
    if u < 0.5:
        x = STRIDE / 2 - STRIDE * u / 0.5            # the sole ahead of the hip (forward +), moving back at SPEED
        return math.degrees(math.asin(x / LEG)), 0.0, True
    v = (u - 0.5) / 0.5
    # (forward from -THMAX to +THMAX, ahead of the straight path mid-swing as the knee lifts the foot)
    return -THMAX * math.cos(math.pi * v) + 14 * math.sin(math.pi * v), -KNEE * math.sin(math.pi * v), False


def pose(ph):
    """Joint pitch (degrees) at walk phase ph in [0, 1); positive pitches a limb forward (towards +z). bob: the hips'
    drop (px, y down) that keeps the planted foot on the floor."""
    tl, kl, pl = _leg(ph % 1)
    tr, kr, pr = _leg((ph + 0.5) % 1)
    stance = tl if pl else tr
    return {
        'thighL': tl, 'shinL': kl, 'thighR': tr, 'shinR': kr,
        'armL': -0.85 * tl, 'foreL': 22 + 0.3 * tl, 'armR': -0.85 * tr, 'foreR': 22 + 0.3 * tr,
        'bob': LEG * (1 - math.cos(math.radians(stance))),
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
            kf = ''.join(f'{k * 100 / KF:.2f}%{{transform:{base} translateY({pose(k / KF)["bob"]:.2f}px)}}' for k in range(KF + 1))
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
        t = f'translate3d({off[0]}px,{off[1] + (P["bob"] if j == "hips" else 0)}px,{off[2]}px)' + (f' {rx(P[j])}' if ax else '')
        return f'<div class="pg" style="transform:{t}">{inner}</div>'
    return node('root'), ''.join(F.css), F.n
