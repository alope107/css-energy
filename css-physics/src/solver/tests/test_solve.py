"""The ported solve, run in Python through cssgraph's backend: what a step's impulses do to the running totals."""
import unittest

from cssgraph import to_css

from solver.broadphase import broadphase
from solver.narrowphase import Narrowphase
from solver.solve import solve
from solver.tests.model import at, evaluate_model, model, simulated, value_of


def step(M, inputs, planes=('F',)):
    """One step's solve; returns its result, the last batch element's values, and each body's final totals."""
    groups = [gr.legacy() for gr in broadphase(M, planes=planes)]
    out = solve(M, groups, Narrowphase(M).run(groups), pseudo_rotation=True)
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


if __name__ == '__main__':
    unittest.main()
