"""The ported solve, run in Python through cssgraph's backend: what a step's impulses do to the running totals."""
import math
import random
import unittest
from unittest import mock

from cssgraph import to_css

from rigid3d import mass_props

from solver.broadphase import broadphase
from solver.narrowphase import Narrowphase
from solver.solve import solve
from solver.tests.model import FLOOR, at, evaluate_model, model, simulated, value_of


def step(M, inputs, planes=('F',)):
    """One step's solve; returns its result, the last batch element's values, and each body's final totals."""
    groups = [gr.legacy() for gr in broadphase(M, planes=planes)]
    out = solve(M, groups, Narrowphase(M).run(groups))
    awake = {f'aw{i}': 1 for i in range(M.N)}
    values = evaluate_model(M, {'gy': 1600, **awake, **inputs})
    last = out.LF - 1
    final = {(i, c): value_of(out.totals.final(i, c), values, last) for i in range(M.N) for c in ('x', 'y', 'z')}
    return out, values[f'L{last}'], final


def velocity(i, x, y, z):
    return {f'v{i}x': x, f'v{i}y': y, f'v{i}z': z}


class Solve(unittest.TestCase):
    def test_a_ball_sinking_into_the_floor_is_pushed_back_up(self):
        M = model([{'r': 10}])
        out, v, final = step(M, {**at(0, 0, -9, 0), **velocity(0, 0, 300, 0), **simulated(0)})
        self.assertEqual(out.NBT, 2)   # the plane batch and one round (empty: one body)
        self.assertGreater(v['b0w0Fpn'], 0)            # a normal impulse
        self.assertLess(final[0, 'y'], -9)             # y points down: up is less
        self.assertAlmostEqual(final[0, 'x'], 0, places=9)

    def test_two_balls_closing_are_pushed_apart(self):
        M = model([{'r': 10}, {'r': 10}])
        out, v, final = step(M, {**at(0, 0, -50, 0), **at(1, 19, -50, 0), **velocity(0, 50, 0, 0),
                                 **velocity(1, -50, 0, 0), **simulated(0, 1)})
        self.assertEqual(out.NBT, 2)   # the plane batch, then one round
        self.assertLess(final[0, 'x'], 0)
        self.assertGreater(final[1, 'x'], 19)
        self.assertAlmostEqual(final[0, 'x'] + final[1, 'x'], 19, places=6)   # equal masses: symmetric

    def test_a_ball_touching_nothing_is_left_alone(self):
        M = model([{'r': 10}, {'r': 10}])
        out, v, final = step(M, {**at(0, 0, -50, 0), **at(1, 200, -50, 0), **simulated(0, 1)})
        # its totals are declared (under gates that stay off), so the final state falls back to the start
        self.assertEqual(to_css(out.totals.final(0, 'x')), 'var(--JP0x, var(--K0x, var(--p0x)))')
        self.assertIsNone(v['K0x'])
        self.assertIsNone(v['JP0x'])
        self.assertEqual(final[0, 'x'], 0)


G = 1600 / 90   # the velocity one step of gravity adds
BOX = {'box': (20, 10, 30)}


def rotation(ax, ay, az):
    """R = Rz Ry Rx, as rigid3d.quat's"""
    cx, sx, cy, sy, cz, sz = (g(a) for a in (ax, ay, az) for g in (math.cos, math.sin))
    return [[cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
            [-sy, cy * sx, cy * cx]]


def boxes(*states, planes=('F',), gravity=1600, stands=False, still=None, was=None):
    """One step of 20 x 10 x 30 boxes given as (predicted position, velocity, spin, angles); each body's velocity and
    spin after it. stands: the solver's STANDS; still, was: each body's sleep count and vertical speed before the step."""
    M = model([BOX] * len(states))
    M.STANDS = stands
    mass_props(M.BODIES, 0.00001)
    inputs = simulated(*range(len(states)))
    for name, given in (('SC', still), ('VY', was)):
        inputs.update({f'{name}{i}': x for i, x in enumerate(given or ())})
    for i, (p, v, w, angles) in enumerate(states):
        M.B[i]['col'] = [tuple(f'var(--R{i}{r}{c})' for r in range(3)) for c in range(3)]
        R = rotation(*angles)
        inputs.update({f'R{i}{r}{c}': R[r][c] for r in range(3) for c in range(3)})
        inputs.update({**at(i, *p), **velocity(i, *v), **{f'o{i}{a}': w[k] for k, a in enumerate('xyz')}})
    groups = [gr.legacy() for gr in broadphase(M, planes=planes)]
    out = solve(M, groups, Narrowphase(M).run(groups))
    values = evaluate_model(M, {'gy': gravity, **{f'aw{i}': 1 for i in range(M.N)}, **inputs})
    total = lambda i, c: value_of(out.totals.final(i, c), values, out.LF - 1)
    return [(tuple(total(i, 'v' + a) for a in 'xyz'), tuple(total(i, 'w' + a) for a in 'xyz')) for i in range(M.N)]


class Patches(unittest.TestCase):
    """Boxes resting on faces: the push acts where in the support patch it stops them from tipping."""
    def near(self, got, want, places=2):
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, places=places)

    def test_a_box_on_the_floor_stops_and_does_not_turn(self):
        ((v, w),) = boxes(((0, -9.7, 0), (0, G, 0), (0.5, 0, 0.5), (0, 0, 0)))
        self.assertAlmostEqual(v[1], 0, places=2)
        self.near(w, (0, 0, 0))

    def test_a_tilt_is_levelled_by_a_share_a_step(self):
        for angles, want in (((0.01, 0, 0), (-0.27, 0, 0)), ((0, 0, 0.01), (0, 0, -0.27))):   # (LEVEL * tilt / step)
            ((v, w),) = boxes(((0, -9.7, 0), (0, G, 0), (0, 0, 0), angles))
            self.near(w, want)

    def test_a_box_partly_off_another_does_not_tip(self):
        below, fall = ((0, -9.7, 0), (0, G, 0), (0, 0, 0), (0, 0, 0)), (0, G, 0)
        for yaw in (0, 0.5):
            for order in (1, -1):   # (either body may be the upper one, and either's face the reference)
                got = boxes(*(below, ((12, -29.3, 0), fall, (0, 0, 0), (0, yaw, 0)))[::order])
                for v, w in got:
                    self.near(w, (0, 0, 0))

    def test_a_stack_solved_from_the_top_is_held(self):
        # three boxes by index from the floor up: the round of the upper two comes before the lower two's, so the top one
        # meets a box that still falls as it does itself
        rest = [((0, -9.7 - 19.7 * k, 0), (0, G, 0), (0, 0, 0), (0, 0, 0)) for k in range(3)]
        self.assertGreater(boxes(*rest)[2][0][1], 0.9 * G)    # (without STANDS it keeps the step's fall)
        for was, still in (((0, 0, 0), (0, 0, 0)), ((0, G, G), (5, 5, 5))):     # (at rest; or not moving, with speed kept)
            states = [(p, (0, G + v0, 0), w, a) for (p, _, w, a), v0 in zip(rest, was)]
            self.assertLess(abs(boxes(*states, stands=True, was=was, still=still)[2][0][1]), 0.2 * G)
        # falling together, nothing is held: no push between them
        fall = [((0, -300 - 19.7 * k, 0), (0, 10 * G, 0), (0, 0, 0), (0, 0, 0)) for k in range(3)]
        for v, _ in boxes(*fall, stands=True, was=(9 * G,) * 3, still=(0, 0, 0)):
            self.assertAlmostEqual(v[1], 10 * G, places=2)   # (var() keeps 6 digits)

    def test_a_box_on_two_others_does_not_slide(self):
        # it meets them one after the other, each off its centre: the first turns it, the second turns it back. Friction
        # must not answer that turn (it pushed the box aside, away from the one solved first, a little every step)
        for side in (1, -1):    # (which of the two has the lower index)
            on = [((x, y, 0), (0, G, 0), (0, 0, 0), (0, 0, 0)) for x, y in ((-23 * side, -9.7), (23 * side, -9.7), (0, -29.3))]
            v, w = boxes(*on, stands=True, was=(0, 0, 0), still=(5, 5, 5))[2]
            self.assertLess(abs(v[0]), 0.005 * G)

    def test_a_box_past_the_edge_still_tips(self):
        # (its centre of mass 2 and 6 px past the lower box's edge; about the edge, a step of gravity at 6 px gives ~0.35)
        for x, least in ((22, 0.1), (26, 0.3)):
            _, (v, w) = boxes(((0, -9.7, 0), (0, G, 0), (0, 0, 0), (0, 0, 0)), ((x, -29.3, 0), (0, G, 0), (0, 0, 0), (0, 0, 0)))
            self.assertGreater(w[2], least)

    def test_boxes_passing_edge_to_edge_do_not_touch(self):
        # both rolled 45 degrees, one about z and one about x: their ridges cross 2 px apart, which no face axis sees
        ridge = (20 + 10) * math.sqrt(0.5), (10 + 30) * math.sqrt(0.5)
        for gap, touches in ((2, False), (-2, True)):
            got = boxes(((0, -100, 0), (0, 0, 0), (0, 0, 0), (0, 0, math.pi / 4)),
                        ((0, -100 - sum(ridge) - gap, 0), (0, 50, 0), (0, 0, 0), (math.pi / 4, 0, 0)), planes=())
            self.assertEqual(abs(got[1][0][1] - 50) > 1, touches, gap)

    def test_a_box_hitting_a_corner_gains_no_energy(self):
        # into the floor and one or two walls in the same step, each stopping part of the same turn
        rng, met = random.Random(3), 0
        walls = {'F': ((0, -1, 0), (0, 0, 0)), 'X': ((-1, 0, 0), (100, 0, 0)), 'Z': ((0, 0, -1), (0, 0, 100))}
        props = [BOX | {'k': 'box', 'h': BOX['box']}]
        mass_props(props, 0.00001)
        im, ii = props[0]['im'], props[0]['ii']
        def energy(v, w, R):
            own = [sum(R[r][c] * w[r] for r in range(3)) for c in range(3)]
            return sum(x * x for x in v) / im + sum(x * x / i for x, i in zip(own, ii))
        with mock.patch.dict(FLOOR, walls):
            for _ in range(60):
                angles = (rng.uniform(-0.1, 0.1), rng.uniform(-3, 3), rng.uniform(-0.1, 0.1))   # (nearly flat)
                R = rotation(*angles)
                reach = [sum(h * abs(R[r][c]) for c, h in enumerate(BOX['box'])) for r in range(3)]
                at_ = tuple(limit - e + rng.uniform(0, 0.8) for limit, e in zip((100, 0, 100), reach))
                v = tuple(rng.uniform(-6, 20) for _ in range(3))
                w = tuple(rng.uniform(-3, 3) for _ in range(3))
                ((v1, w1),) = boxes((at_, v, w, angles), planes=tuple(walls), gravity=0)
                met += v1 != v
                self.assertLess(energy(v1, w1, R), energy(v, w, R) * 1.001)
        self.assertGreater(met, 50)

    def test_a_box_against_a_wall_is_not_driven_into_it(self):
        # hit straight on by an equal box: against the wall it gives way a tenth as much as the other one does
        for wall, share in (((-1, 0, 0), 0.1), ((1, 0, 0), 1)):   # (the wall behind it, or one it isn't touching)
            with mock.patch.dict(FLOOR, {'X': (wall, (20 if wall[0] < 0 else -90, 0, 0))}):
                (v0, _), (v1, _) = boxes(((0.1, -500, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0)),
                                         ((-39, -500, 0), (90, 0, 0), (0, 0, 0), (0, 0, 0)),
                                         planes=('F', 'X'), gravity=0)
            self.assertAlmostEqual(v0[0] / (90 - v1[0]), share, places=2)

    def test_a_pair_keeps_its_momentum(self):
        # colliding and rubbing at any angle, unequal inertias; no gravity, so neither box counts as the lower one
        rng, met = random.Random(1), 0
        props = [BOX | {'k': 'box', 'h': BOX['box']}]
        mass_props(props, 0.00001)
        im, ii = props[0]['im'], props[0]['ii']
        def momentum(states):   # linear, then angular about the origin; and the kinetic energy
            total, energy = [0.0] * 6, 0
            for p, v, w, angles in states:
                R = rotation(*angles)
                own = [sum(R[r][c] * w[r] for r in range(3)) for c in range(3)]
                spin = [sum(R[r][c] * own[c] / ii[c] for c in range(3)) for r in range(3)]
                mv = [x / im for x in v]
                orbit = [p[1] * mv[2] - p[2] * mv[1], p[2] * mv[0] - p[0] * mv[2], p[0] * mv[1] - p[1] * mv[0]]
                total = [t + x for t, x in zip(total, (*mv, *(a + b for a, b in zip(spin, orbit))))]
                energy += sum(x * x for x in v) / im / 2 + sum(x * x / i for x, i in zip(own, ii)) / 2
            return total, energy
        for _ in range(60):
            turn = lambda: tuple(rng.uniform(-3, 3) for _ in range(3))
            way = [rng.gauss(0, 1) for _ in range(3)]
            size = math.hypot(*way)
            apart = rng.uniform(18, 40)
            before = [((0, -500, 0), (0, 0, 0), turn(), turn()),
                      ((way[0] / size * apart, -500 + way[1] / size * apart, way[2] / size * apart),
                       tuple(-150 * x / size + rng.uniform(-40, 40) for x in way), turn(), turn())]
            got = boxes(*before, planes=(), gravity=0)
            if math.dist(got[0][0], (0, 0, 0)) < 1:
                continue
            met += 1
            (was, energy), (now, left) = (momentum(x) for x in (before, [(p, v, w, angles) for (p, _, _, angles), (v, w) in zip(before, got)]))
            for k, scale in ((0, 150 / im), (3, 150 * 30 / im)):   # (values keep 6 significant digits)
                for a, b in zip(was[k:k + 3], now[k:k + 3]):
                    self.assertAlmostEqual(a / scale, b / scale, places=3)
            self.assertLess(left, energy * 1.001)
        self.assertGreater(met, 40)

    def test_a_lower_box_takes_torque_only_in_a_collision_in_the_air(self):
        # (landing on one side of it: at rest it would turn back and forth between the load and the floor)
        for height, speed, turns in ((-100, G, False), (-100, 400, True), (-9.7, 400, False)):
            (_, w), _ = boxes(((0, height, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0)),
                              ((25, height - 19.7, 0), (0, speed, 0), (0, 0, 0), (0, 0, 0)))
            self.assertEqual(abs(w[2]) > 0.1, turns, w)


if __name__ == '__main__':
    unittest.main()
