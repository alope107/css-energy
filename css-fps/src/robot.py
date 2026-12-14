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

def pose(ph):
    """Joint pitch (degrees) at walk phase ph in [0, 1); positive pitches a limb forward (towards +z)."""
    s = math.sin(2 * math.pi * ph)
    c = math.cos(2 * math.pi * ph)
    knee = lambda v: max(0.0, v)
    return {
        'thighL': 28 * s, 'shinL': -38 * knee(-c), 'thighR': -28 * s, 'shinR': -38 * knee(c),
        'armL': -24 * s, 'foreL': 22 + 8 * s, 'armR': 24 * s, 'foreR': 22 - 8 * s,
        'bob': -2.2 * abs(c),
    }


def rx(deg):
    # CSS rotateX(a) with y down: positive a tips +y toward +z? rotateX(a): y' = y cos - z sin, z' = y sin + z cos.
    # A leg hanging along +y pitched forward (towards +z) needs z' > 0: rotateX(+a).
    return f'rotateX({deg:.2f}deg)'


def html_css(pre, faces_cls, live=True, cycle=0.9):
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
            frames = [(k / 8, pose(k / 8)[j]) for k in range(9)]
            kf = ''.join(f'{t * 100:.1f}%{{transform:{base} {rx(v)}}}' for t, v in frames)
            css.append(f'@keyframes {pre}{j}{{{kf}}}.{pre}-{j}{{animation:{pre}{j} {cycle}s linear infinite}}')
        if live and j == 'hips':
            kf = ''.join(f'{k * 100 / 8:.1f}%{{transform:{base} translateY({pose(k / 8)["bob"]:.2f}px)}}' for k in range(9))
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
