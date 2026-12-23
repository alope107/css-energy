"""The talk's page (TALK=1, `make talk`): css-physics in 2D, and the camera move that shows it was 3D all along.

Squares drop into an empty 2D playfield, one after the other, and make a pyramid. The camera moves round: they are cubes
(with ROWS over 1, there are more pyramids behind the first). A ball flies in over the viewer's shoulder and knocks it all over; from then
on it is css-physics, for whoever has the pointer.

One engine runs all of it. In 2D (--flat: 1) only the front row of bodies is simulated, held in its plane: LF writes no
motion across it into the registers (lock()). Each body of the rows behind is a copy of the one in front: they aren't
simulated, their registers take the front one's state every pass, so whatever is done to the 2D scene, they are exactly
behind it. The 2D camera is square to the plane and all but orthographic, which hides them. When --flat drops to 0 every
body is on its own, from the state it is in: nothing is handed over.

--entered is how many bodies are in play: the squares in their order, then the ball. One that isn't yet waits at its start
state, out of view, and isn't simulated (waiting()); its start state's velocity is what it enters with.

  gen3d.py   takes the bodies, the scene, the pointer's ray and the lock from here
  talk.css   the 2D look and the sequence: its times, its easings, the camera's way (plain CSS: edit it there)
  talk.html  the page: the steps are radio buttons (the arrow keys go through them)

The camera is 7 numbers (CAMERA), the same in the CSS transform (talk.css .view, .cam) and in the pointer's ray (Lens): it
looks at a point (lookX lookY lookZ) from 1 / persp away, turned by yaw and pitch, and draws what is at that distance zoom
times as large. persp goes to (nearly) 0 for the 2D view, where a distance would go to infinity.
"""
import math
import os

from cssgraph import ANY, FLAG, Vec3, cos, min_, sin
from rigid3d import S

ROWS = int(os.environ.get('ROWS', 1))       # pyramids, one behind the other (3: two more come out as the camera moves round)
ROW_GAP = 80        # between two rows' planes (the cubes are 50 deep)
ROW_Z = [ROW_GAP * ((ROWS - 1) / 2 - r) for r in range(ROWS)]      # the front row first (+z is towards the viewer)

# The pyramid's squares in the order they drop: (x, layer, colour). HALF: half their side; GAP: between two of a layer, more
# than the solver's MARGIN, so that one that falls doesn't touch one that waits beside it.
HALF, GAP = 25, 6
_X = HALF * 2 + GAP
SQUARES = [(-_X, 0, '#f2b134'), (0, 0, '#ed6a5a'), (_X, 0, '#9b8cff'),
           (-_X / 2, 1, '#5aa9e6'), (_X / 2, 1, '#7bd389'), (0, 2, '#ff8fb1')]
FRONT = len(SQUARES)        # bodies in the 2D scene
# A square waits this far above its place in the pyramid: above the view, and as they wait in the pyramid's shape, they
# land as one even if they all drop at once (into 3D before the last has dropped)
DROP = 350
BALL = FRONT * ROWS         # the ball's index (the last body)
BALL_BODY = dict(k='sph', r=36, col='#ff9f43', dens=5 * ROWS)     # (heavy: it goes through every row)
BALL_START = S(-180, -150, 850, v=(340, -195, -1500))   # (on the viewer's left: it hits the front pyramid's middle, low)
RANGES = dict(z=(-420, 900))        # gen3d.py's register ranges, but for the ball's start

CAMERA = ('yaw', 'pitch', 'zoom', 'persp', 'lookX', 'lookY', 'lookZ')


def front(i):
    """the front row's body that body i is (a copy of)"""
    return i % FRONT


# ---- the scene -------------------------------------------------------------------------------------------------------
def bodies():
    """ROWS rows of SQUARES, the colours moved along by a few in each row, and the ball"""
    return [dict(k='box', h=(HALF,) * 3, col=SQUARES[(i + 2 * r) % FRONT][2]) for r in range(ROWS) for i in range(FRONT)] + [BALL_BODY]


def scenes():
    """the start states, {name: [state]}: every square DROP above its place, the ball where it is thrown from"""
    return {'pyramid': [S(x, -HALF - 2 * HALF * layer - DROP, z) for z in ROW_Z for x, layer, _ in SQUARES] + [BALL_START]}


def css_class(i):
    """body i's class on the page (talk.css)"""
    return 'ball' if i == BALL else 'behind' if front(i) != i else ''


# ---- the plane -------------------------------------------------------------------------------------------------------
def waiting(br):
    """{body: 1 while it isn't simulated}, flags.read_back's `off`: a square or the ball until it has entered, a square behind
    while it only copies the one in front"""
    entered = br.prop('entered')
    off = {i: i + 0.5 - entered > 0 for i in range(FRONT)}
    off.update((i, br.flag('flat')) for i in range(FRONT, BALL))
    off[BALL] = FRONT + 0.5 - entered > 0
    return off


def rest(br):
    """While --flat is 1, the rows behind cost the solver nothing: no wake checks (LT), no contact tests between rows (L0)."""
    p = br.program
    flat = br.flag('flat')
    with p.stage('LT'), p.when(flat, overrides=True):
        for i in range(FRONT, BALL):
            p.let(f'as{i}', 0, kind=FLAG, keep=True)
    with br.level(0), p.when(flat, overrides=True):
        for a in range(FRONT):
            for b in range(FRONT, BALL):
                p.let(f'np{a}_{b}', 0, kind=FLAG, keep=True)


def lock(br, level, fields):
    """(LF) While --flat is 1: a body's next state across the plane is its row's, at rest (an orientation (oa ob oc) is
    along its axis: solver/orient.py), and behind the front row all of it is the front one's."""
    p = br.program
    across = {'oa': 0, 'ob': 0, 'vz': 0, 'wx': 0, 'wy': 0}
    with br.level(level), p.when(br.flag('flat'), overrides=True):
        for i in range(BALL):
            row = dict(across, z=ROW_Z[i // FRONT])
            copied = () if front(i) == i else [fl for fl in fields if fl not in row]
            for fl, value in row.items():
                p.let(f'N{fl}{i}', value, kind=ANY, keep=True)
            for fl in copied:
                p.let(f'N{fl}{i}', br.prop(f'{fl.upper()}{front(i)}'), kind=ANY, keep=True)
            if copied:
                p.let(f'NSC{i}', br.prop(f'SC{front(i)}'), kind=ANY, keep=True)


def plumb(br, level, new):
    """(LF) While --plumb is 1 (the squares are dropping) a square only moves up and down: it neither slides nor turns. A
    square that lands on two others hits one of them first, by a rounding: free, it slid or rolled off, each time otherwise.
    --fall is the fastest it falls (new: final_state's values): Firefox's contacts start a step or more late, and a square
    that has sunk 22 px into the one below by then would be pushed out sideways, not up: it went through."""
    p = br.program
    with br.level(level), p.when(br.flag('plumb'), overrides=True):
        for i in range(FRONT):
            # (new is there only in a pass that steps: in another the speed stays)
            steps = br.prop(f'ac{i}')
            speed = steps * br.read(new[i, 'vy']) + (1 - steps) * br.prop(f'VY{i}')
            for fl, value in dict(x=br.prop(f'X{i}'), oc=br.prop(f'OC{i}'), vx=0, wz=0, vy=min_(br.prop('fall'), speed)).items():
                p.let(f'N{fl}{i}', value, kind=ANY, keep=True)


def way_in(br, wz):
    """broadphase's plane_mask: 1 while the ball comes in through the front wall (from outside, inwards: it can't leave so).
    The wall wouldn't stop it, but it would rub on it and lose its aim."""
    z, vz = br.prop(f'Z{BALL}'), br.prop(f'VZ{BALL}')
    return lambda i, plane: (z - wz > 0) * (0 - vz > 0) if (i, plane) == (BALL, 'Z') else None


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
