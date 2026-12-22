"""The ported solve, run in Python through cssgraph's backend: what a step's impulses do to the running totals."""
import math
import unittest

from cssgraph import to_css

from rigid3d import mass_props

from solver.broadphase import broadphase
from solver.narrowphase import Narrowphase
from solver.solve import solve
from solver.tests.model import at, evaluate_model, model, simulated, value_of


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


def boxes(*states, planes=('F',)):
    """One step of 20 x 10 x 30 boxes given as (predicted position, velocity, spin, angles); each body's velocity and
    spin after it."""
    M = model([BOX] * len(states))
    mass_props(M.BODIES, 0.00001)
    inputs = simulated(*range(len(states)))
    for i, (p, v, w, angles) in enumerate(states):
        M.B[i]['col'] = [tuple(f'var(--R{i}{r}{c})' for r in range(3)) for c in range(3)]
        R = rotation(*angles)
        inputs.update({f'R{i}{r}{c}': R[r][c] for r in range(3) for c in range(3)})
        inputs.update({**at(i, *p), **velocity(i, *v), **{f'o{i}{a}': w[k] for k, a in enumerate('xyz')}})
    groups = [gr.legacy() for gr in broadphase(M, planes=planes)]
    out = solve(M, groups, Narrowphase(M).run(groups))
    values = evaluate_model(M, {'gy': 1600, **{f'aw{i}': 1 for i in range(M.N)}, **inputs})
    total = lambda i, c: value_of(out.totals.final(i, c), values, out.LF - 1)
    return [(tuple(v[k] + (total(i, a) - p[k] - total(i, 'e' + a)) / M.STEP for k, a in enumerate('xyz')),
             tuple(w[k] + total(i, 't' + a) / M.STEP for k, a in enumerate('xyz')))
            for i, (p, v, w, angles) in enumerate(states)]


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


if __name__ == '__main__':
    unittest.main()
