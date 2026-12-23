"""The talk's page (TALK=1, `make talk`): css-physics in 2D, and the camera move that shows it was 3D all along.

Squares drop into an empty 2D playfield, one after the other, and make a triangle. The camera goes once around them:
they are cubes. On its way more cubes drop in, in front of them and behind, and the triangle becomes a pyramid. When the
camera has come to rest a ball flies in from the viewer's side and knocks it over; from then on it is css-physics, for whoever has the pointer.

One engine runs all of it. In 2D (--flat: 1) the squares are held in their plane: LF writes no motion across it into the
registers (lock()). The 2D camera is square to the plane and all but orthographic. When --flat drops to 0 every body goes
on from the state it is in: nothing is handed over.

--entered is how many bodies are in play, in their order: the squares, the cubes that fill the pyramid, the ball. One that
isn't yet waits at its start state, out of view, and isn't simulated (waiting()); its start state's velocity is what it
enters with.

  gen3d.py   takes the bodies, the scene, the pointer's ray and the lock from here
  talk.css   the 2D look and the sequence: its times, its easings, the camera's way (plain CSS: edit it there)
  talk.html  the page: the steps are radio buttons (the arrow keys go through them)

The camera is 7 numbers (CAMERA), the same in the CSS transform (talk.css .view, .cam) and in the pointer's ray (Lens): it
looks at a point (lookX lookY lookZ) from 1 / persp away, turned by yaw and pitch, and draws what is at that distance zoom
times as large. persp goes to (nearly) 0 for the 2D view, where a distance would go to infinity.
"""
import math
import random

from cssgraph import ANY, Vec3, cos, sin
from rigid3d import S

# The pyramid: 3 x 3 cubes, then 4 crosswise, then 1. Its middle row (z 0) is the 2D triangle, 3 + 2 + 1, in one plane; the
# rows before and behind it are 3 + 1. So every cube stands on its own row and has nothing above its place: the rows can
# be dropped in after the triangle. (With 2 x 2 in the middle, the triangle's upper squares would hang over the places
# of the cubes behind.)
# HALF: half a cube's side; GAP: between two of a layer. (x, layer, row, colour) in the order they drop, x and row in STEPs.
HALF, GAP = 25, 6
STEP = HALF * 2 + GAP
YELLOW, RED, VIOLET, BLUE, GREEN, PINK = '#f2b134', '#ed6a5a', '#9b8cff', '#5aa9e6', '#7bd389', '#ff8fb1'
SQUARES = [(-1, 0, 0, YELLOW), (0, 0, 0, RED), (1, 0, 0, VIOLET), (-0.5, 1, 0, BLUE), (0.5, 1, 0, GREEN), (0, 2, 0, PINK)]
FILL = [(-1, 0, -1, GREEN), (0, 0, -1, PINK), (1, 0, -1, BLUE), (-1, 0, 1, PINK), (0, 0, 1, GREEN), (1, 0, 1, YELLOW),
        (0, 1, -1, RED), (0, 1, 1, VIOLET)]
CUBES = SQUARES + FILL
FRONT = len(SQUARES)        # bodies in the 2D scene
# A cube waits above the view (the 3D one sees further up) and falls from there as it likes, a little off its place (ASIDE,
# px), tilted (TILT, radians) and turning (SPIN, radians a second), each by at most this. What it does then is the
# physics'; SEED draws starts from which the pyramid stands, a bit crooked, in time with talk.css's drops and on a slow
# machine (fewer steps between them). Most don't: at 1000 px/s a tilted cube lands on a corner, and exact physics topples
# nearly all of these triangles. Of 1500 seeds 24 stood in 2D whatever the timing, and of the best 16 of those only this one
# also filled out to a pyramid every time. Another shape, timing, gravity or solver may need another
# (the layers wait APART: resting on each other up there, the ones still waiting nudged the one that left)
DROP, FILL_DROP, APART = 350, 470, 12
ASIDE, TILT, SPIN, SEED = 1.5, 0.04, 0.3, 615
BALL = len(CUBES)           # the ball's index (the last body)
BALL_BODY = dict(k='sph', r=36, col='#ff9f43', dens=10)
BALL_START = S(-200, -150, 850, v=(540, -60, -2000))    # (on the viewer's left; it hits the front row's middle, low: most of it goes)
RANGES = dict(z=(-420, 900))        # gen3d.py's register ranges, but for the ball's start

CAMERA = ('yaw', 'pitch', 'zoom', 'persp', 'lookX', 'lookY', 'lookZ')


# ---- the scene -------------------------------------------------------------------------------------------------------
def bodies():
    """CUBES and the ball"""
    return [dict(k='box', h=(HALF,) * 3, col=cube[3]) for cube in CUBES] + [BALL_BODY]


def place(i):
    """where cube i stands in the pyramid"""
    x, layer, row, _ = CUBES[i]
    return x * STEP, -HALF - 2 * HALF * layer, row * STEP


def scenes():
    """the start states, {name: [state]}: every cube above its place, a little off it, tilted and turning (in 2D only within
    the plane), the ball where it is thrown from"""
    rng = random.Random(SEED)
    def loose(i):
        (x, y, z), flat = place(i), i < FRONT
        off = lambda most: rng.uniform(-most, most)
        across = lambda most: 0 if flat else off(most)
        wait = (DROP if flat else FILL_DROP) + APART * CUBES[i][1]
        return S(x + off(ASIDE), y - wait, z + across(ASIDE), (across(TILT), across(TILT), off(TILT)),
                 w=(across(SPIN), across(SPIN), off(SPIN)))
    return {'pyramid': [loose(i) for i in range(BALL)] + [BALL_START]}


def css_class(i):
    """body i's class on the page (talk.css)"""
    return 'ball' if i == BALL else 'fill' if i >= FRONT else ''


# ---- the plane -------------------------------------------------------------------------------------------------------
def waiting(br):
    """{body: 1 until it has entered}: flags.read_back's `off`"""
    return {i: i + 0.5 - br.prop('entered') > 0 for i in range(BALL + 1)}


def lock(br, level):
    """(LF) While --flat is 1 the squares' next state across the plane is what it was: a place, a turn (an orientation
    (oa ob oc) is along its axis: solver/orient.py); or 0: a speed"""
    p = br.program
    with br.level(level), p.when(br.flag('flat'), overrides=True):
        for i in range(FRONT):
            for fl in ('z', 'oa', 'ob', 'vz', 'wx', 'wy'):
                p.let(f'N{fl}{i}', 0 if fl[0] in 'vw' else br.prop(f'{fl.upper()}{i}'), kind=ANY, keep=True)


def way_in(br, wz, ceil):
    """broadphase's plane_mask: 1 while a body comes in from outside the tray (inwards: it can't leave so), the ball through
    the front wall, the cubes through the ceiling. Neither would stop them, but the wall would rub on the ball, which then
    missed, and the ceiling pushed the cubes down and aside: they landed already sliding."""
    def coming(i, plane):
        if (i, plane) == (BALL, 'Z'):
            z, vz = br.prop(f'Z{i}'), br.prop(f'VZ{i}')
            return (z - wz > 0) * (0 - vz > 0)
        if i < BALL and plane == 'C':       # (above it, or just under it and falling fast)
            return br.prop(f'VY{i}') - 8 * (br.prop(f'Y{i}') + ceil) > 0
    return coming


# ---- the camera ------------------------------------------------------------------------------------------------------
def views(tray, width, height, persp, tilt, ty, dist, yaw):
    """the two cameras, {name: CAMERA's values}: '2D', square to the squares' plane, the tray filling the view, and '3D',
    css-physics's own (gen3d.py's constants), which looks at the point of its axis level with the tray's middle"""
    wx, ceil = tray
    t, away = math.radians(tilt), persp + dist
    return {'2D': dict(yaw=0, pitch=0, zoom=min(0.93 * width / (2 * wx), 0.93 * height / ceil), persp=2e-6,
                       lookX=0, lookY=-ceil / 2, lookZ=0),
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
    """talk.css with its places filled: __2D__, __3D__ (a camera's declarations), __2D_yaw__ … (one value of one)"""
    for name, view in consts['VIEWS'].items():
        css = css.replace(f'__{name}__', ';'.join(f'--{k}:{v:.7g}' for k, v in view.items()))
        for k, v in view.items():
            css = css.replace(f'__{name}_{k}__', f'{v:.7g}')
    return css
