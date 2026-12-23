"""The talk's page (TALK=1, `make talk`): css-physics in 2D, and the camera move that shows it was 3D all along.

One engine runs both. In 2D (--flat: 1) only the front row of bodies is simulated, held in its plane: LF writes no
motion across it into the registers (lock()). Behind it stand ROWS - 1 more rows, each body a copy of the one in front:
they aren't simulated, their registers take the front one's state every pass, so whatever is done to the 2D scene, they
are exactly behind it. The 2D camera is square to the plane and all but orthographic, which hides them. When --flat
drops to 0 every body is on its own, from the state it is in: nothing is handed over.

  gen3d.py   takes the bodies, the scenes, the pointer's ray and the lock from here
  talk.css   the 2D look and the transition: its times, its easings, the camera's way (plain CSS: edit it there)
  talk.html  the page: the steps are radio buttons (the arrow keys go through them)

The camera is 7 numbers (CAMERA), the same in the CSS transform (talk.css .view, .cam) and in the pointer's ray (Lens): it
looks at a point (lookX lookY lookZ) from 1 / persp away, turned by yaw and pitch, and draws what is at that distance zoom
times as large. persp goes to (nearly) 0 for the 2D view, where a distance would go to infinity.
"""
import math

from cssgraph import ANY, FLAG, Vec3, cos, sin
from rigid3d import S

FRONT = 8           # bodies in the 2D scene
ROWS = 3            # rows of them, one behind the other
ROW_GAP = 110       # between two rows' planes (the bodies are at most 72 deep)
ROW_Z = [ROW_GAP * ((ROWS - 1) / 2 - r) for r in range(ROWS)]      # the front row first (+z is towards the viewer)

CAMERA = ('yaw', 'pitch', 'zoom', 'persp', 'lookX', 'lookY', 'lookZ')


def front(i):
    """the front row's body that body i is (a copy of)"""
    return i % FRONT


# ---- the scene -------------------------------------------------------------------------------------------------------
def bodies(base):
    """ROWS rows of base's bodies: the same shapes, the colours moved along by a few in each row"""
    assert len(base) == FRONT, len(base)
    return [dict(b, col=base[(i + 3 * r) % FRONT]['col']) for r in range(ROWS) for i, b in enumerate(base)]


# The front row's start states, in the order of gen3d.py's BODIES: two cubes (50), a brick (72 x 36), a plank (124 x 18),
# balls of radius 28, 22, 18, 24. Each (x, y, angle, vx, vy, spin): y down from the floor at 0, radians.
SCENES_2D = {
    'tower': [(70, -25), (70, -75), (70, -118), (70, -145),
              (-235, -28, 0, 560), (-150, -190, 0, 260), (70, -172), (240, -24, 0, -300)],
    'rain': [(-190, -120, 0.4, 0, 0, 2), (-60, -215, 1.1, 0, 0, -3), (60, -110, 0.7, 0, 0, 2), (150, -225, 0.3, 0, 0, -1),
             (-130, -235, 0, 60), (0, -140), (215, -130, 0, -80), (-240, -210, 0, 90)],
    'stack': [(-40, -25), (40, -25), (0, -86), (0, -59),
              (-190, -28), (-130, -22), (0, -122), (170, -24)],
}


def scenes():
    """SCENES_2D with every row in place: {name: [start state]}"""
    def state(z, x, y, angle=0, vx=0, vy=0, spin=0):
        return S(x, y, z, (0, 0, angle), (vx, vy, 0), (0, 0, spin))
    return {name: [state(z, *body) for z in ROW_Z for body in row] for name, row in SCENES_2D.items()}


# ---- the plane -------------------------------------------------------------------------------------------------------
def behind(flat):
    """{body: 1 while it only copies the one in front}: flags.read_back's `off`"""
    return {i: flat for i in range(FRONT, FRONT * ROWS)}


def rest(br):
    """While --flat is 1, the rows behind cost the solver nothing: no wake checks (LT), no contact tests between rows (L0:
    they are ROW_GAP apart, but a plank's bounding sphere reaches further)."""
    p, n = br.program, FRONT * ROWS
    flat = br.flag('flat')
    with p.stage('LT'), p.when(flat, overrides=True):
        for i in behind(flat):
            p.let(f'as{i}', 0, kind=FLAG, keep=True)
    with br.level(0), p.when(flat, overrides=True):
        for a in range(FRONT):
            for b in range(FRONT, n):
                p.let(f'np{a}_{b}', 0, kind=FLAG, keep=True)


def lock(br, level, fields):
    """(LF) While --flat is 1: a body's next state across the plane is its row's, at rest (an orientation (oa ob oc) is
    along its axis: solver/orient.py), and behind the front row all of it is the front one's."""
    p = br.program
    across = {'oa': 0, 'ob': 0, 'vz': 0, 'wx': 0, 'wy': 0}
    with br.level(level), p.when(br.flag('flat'), overrides=True):
        for i in range(FRONT * ROWS):
            row = dict(across, z=ROW_Z[i // FRONT])
            copied = () if front(i) == i else [fl for fl in fields if fl not in row]
            for fl, value in row.items():
                p.let(f'N{fl}{i}', value, kind=ANY, keep=True)
            for fl in copied:
                p.let(f'N{fl}{i}', br.prop(f'{fl.upper()}{front(i)}'), kind=ANY, keep=True)
            if copied:
                p.let(f'NSC{i}', br.prop(f'SC{front(i)}'), kind=ANY, keep=True)


# ---- the camera ------------------------------------------------------------------------------------------------------
def views(tray, width, height, persp, tilt, ty, dist, yaw):
    """the two cameras, {name: CAMERA's values}: '2D', square to the front row's plane, the tray filling the view, and '3D',
    css-physics's own (gen3d.py's constants), which looks at the point of its axis level with the tray's middle"""
    wx, ceil = tray
    t, away = math.radians(tilt), persp + dist
    return {'2D': dict(yaw=0, pitch=0, zoom=min(0.93 * width / (2 * wx), 0.93 * height / ceil), persp=2e-6,
                       lookX=0, lookY=-ceil / 2, lookZ=ROW_Z[0]),
            '3D': dict(yaw=yaw, pitch=t, zoom=persp / away, persp=1 / away,
                       lookX=-ty * math.sin(t) * math.sin(yaw), lookY=-ty * math.cos(t), lookZ=ty * math.sin(t) * math.cos(yaw))}


class Lens:
    """The camera the pointer looks through (cssgraph; made and read at L0 while the pointer is down)."""
    START, UNIT = 600, 400      # the ray starts this far before the point looked at (in front of every body), and t counts in these

    def __init__(self, p, values):
        """values: CAMERA's, as the levels read them"""
        self.at = Vec3(*(values[f'look{a}'] for a in 'XYZ'))
        self.zoom, self.persp = values['zoom'], values['persp']
        self.cy, self.sy = p.let('cyw', cos(values['yaw'])), p.let('syw', sin(values['yaw']))
        self.cp, self.sp = p.let('cpt', cos(values['pitch'])), p.let('spt', sin(values['pitch']))

    def world(self, x, y, z):
        """a direction of the camera's (x right, y down, z towards it) in the world"""
        depth = z * self.cp - y * self.sp
        return Vec3(x * self.cy - depth * self.sy, y * self.cp + z * self.sp, x * self.sy + depth * self.cy)

    def ray(self, sx, sy):
        """the ray through the view's point (sx, sy): (origin, direction). It starts near the scene, not at the camera:
        from 500000 away a var()'s 6 digits would miss the bodies"""
        x, y = sx / self.zoom, sy / self.zoom
        near, spread = 1 - self.START * self.persp, self.UNIT * self.persp
        return self.at + self.world(x * near, y * near, self.START), self.world(x * spread, y * spread, -self.UNIT)

    def screen(self, point):
        """the view's point where a world point is drawn"""
        d = point - self.at
        x, depth = d.x * self.cy + d.z * self.sy, d.z * self.cy - d.x * self.sy
        y, z = d.y * self.cp - depth * self.sp, d.y * self.sp + depth * self.cp
        scale = self.zoom / (1 - z * self.persp)
        return x * scale, y * scale

    @property
    def axes(self):
        """the screen's x and y in the world"""
        return self.world(1, 0, 0), self.world(0, 1, 0)


# ---- the page --------------------------------------------------------------------------------------------------------
def fill(css, consts):
    """talk.css with its places filled: __2D__, __3D__ (a camera's declarations), __2D_yaw__ … (one value of one), and the
    front row's plane"""
    for name, view in consts['VIEWS'].items():
        css = css.replace(f'__{name}__', ';'.join(f'--{k}:{v:.7g}' for k, v in view.items()))
        for k, v in view.items():
            css = css.replace(f'__{name}_{k}__', f'{v:.7g}')
    return css.replace('__FRONT_Z__', f'{ROW_Z[0]:g}')
