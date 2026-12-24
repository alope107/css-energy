"""The ported final stages, run in Python through cssgraph's backend: the predicted orientation, the final state, and
the registers' next values."""
import math
import unittest

from solver.broadphase import broadphase
from solver.narrowphase import Narrowphase
from solver.solve import solve
from solver.bridge import Bridge
from solver.state import final_state, held, predict_orientation, writeback
from solver.tests.model import FIELDS, at, evaluate_model, model, simulated, value_of

H = round(1 / 90, 9)
SLEEP_K = 4


def step(M, inputs, wake=None):
    """One whole step from the registers' values (inputs: --X0…, --VX0…, the predicted --p0x…); returns the final
    state's values {(i, field): value} and the final element's values."""
    for i, b in enumerate(M.BODIES):
        if b['k'] == 'box':
            c = M.cur[i]
            M.B[i]['q'], M.B[i]['col'] = predict_orientation(M, i, c, M.B[i]['o'])
    groups = [gr.legacy() for gr in broadphase(M, planes=('F',))]
    M.solve = solve(M, groups, Narrowphase(M).run(groups))
    new = final_state(M)
    writeback(M, new, M.solve.LF, FIELDS, SLEEP_K, wake)
    values = evaluate_model(M, {'gy': 1600, **{f'aw{i}': 1 for i in range(M.N)}, **inputs})
    return {key: value_of(e, values, M.solve.LF) for key, e in new.items()}, values[f'L{M.solve.LF}']


def registers(i, x, y, z, vx=0, vy=0, vz=0):
    return {f'X{i}': x, f'Y{i}': y, f'Z{i}': z, f'VX{i}': vx, f'VY{i}': vy, f'VZ{i}': vz}


class Held(unittest.TestCase):
    def holders(self, names, **inputs):
        """which of three bodies are held, by the pointers `names`"""
        M = model([{'r': 10}] * 3)
        br = Bridge.of(M)
        br.holds = names
        with br.level(0):
            for i in range(3):
                br.program.let(f'held{i}', held(br, i))
        v = evaluate_model(M, inputs)['L0']
        return [i for i in range(3) if v[f'held{i}'] == 1]

    def test_the_pointer_holds_its_body_and_a_press_that_missed_none(self):
        self.assertEqual(self.holders(('GIr',), GIr=2), [1])
        self.assertEqual(self.holders(('GIr',), GIr=0), [])
        self.assertEqual(self.holders(('GIr',), GIr=4), [])     # (N + 1: missed)

    def test_several_pointers_hold_a_body_each_or_the_same(self):
        both = ('GIr', 'GIr_1')
        self.assertEqual(self.holders(both, GIr=1, GIr_1=3), [0, 2])
        self.assertEqual(self.holders(both, GIr=0, GIr_1=3), [2])
        self.assertEqual(self.holders(both, GIr=2, GIr_1=2), [1])
        self.assertEqual(self.holders(both, GIr=4, GIr_1=0), [])


class FinalState(unittest.TestCase):
    def test_a_falling_ball_keeps_its_predicted_motion(self):
        M = model([{'r': 10}])
        # in the air: the solve leaves it where the prediction put it, at the velocity that got it there
        new, v = step(M, {**registers(0, 0, -200, 0, vy=100), **at(0, 0, -200 + 103 * H, 0), 'v0y': 103,
                          **simulated(0)})
        # (values read through var() keep 6 significant digits, as in Chrome)
        self.assertAlmostEqual(new[0, 'y'], -200 + 103 * H, delta=1e-3)
        self.assertAlmostEqual(new[0, 'vy'], 103, delta=0.05)
        self.assertEqual(v['mv0'], 1)                      # moving: the sleep count restarts
        self.assertEqual(float(v['NSC0']), 0)
        self.assertAlmostEqual(float(v['Nvy0']), 103, delta=0.05)

    def test_what_a_body_did_not_move_by_is_not_speed(self):
        # at 90 px/s (1 px a step), pushed back by some of it, as between two contacts that face each other
        # (css-fps's setting; without it the speed is what the solve left)
        for moved, kept in ((1, 90), (0.7, 90), (1 / 3, 45), (0, 0), (-0.5, 0)):
            for keeps, want in ((1.5, kept), (None, 90)):
                M = model([{'r': 10}])
                M.KEEPS = keeps
                new, v = step(M, {**registers(0, 0, -200, 0, vx=90), **at(0, moved, -200, 0), 'v0x': 90, **simulated(0)})
                self.assertAlmostEqual(new[0, 'vx'], want, delta=0.3)

    def test_a_still_ball_counts_towards_sleep(self):
        M = model([{'r': 10}])
        new, v = step(M, {**registers(0, 0, -200, 0), **at(0, 0, -200, 0), **simulated(0), 'SC0': 2})
        self.assertEqual(v['mv0'], 0)
        self.assertEqual(float(v['NSC0']), 3)
        self.assertEqual(new[0, 'qw'], 1)                  # its orientation, normalized

    def test_a_spinning_ball_turns_once_in_the_final_state(self):
        M = model([{'r': 10}])
        w = 9.0   # rad/s about y
        new, v = step(M, {**registers(0, 0, -200, 0), **at(0, 0, -200, 0), **simulated(0), 'o0y': w})
        half = w * H / 2   # (its length sl0 is read back to 6 significant digits)
        self.assertAlmostEqual(new[0, 'qw'], 1 / math.hypot(1, half), places=5)
        self.assertAlmostEqual(new[0, 'qy'], half / math.hypot(1, half), places=5)
        self.assertAlmostEqual(new[0, 'wy'], w, places=5)

    def test_a_box_turned_upside_down_keeps_w_non_negative(self):
        M = model([{'box': (10, 10, 10)}, {'r': 10}])   # (a box's L1 matrix is gated on a neighbour flag)
        # the registers hold (0, 1, 0, 0) (w = 0); a small turn about x sends w negative
        new, v = step(M, {**registers(0, 0, -200, 0), **at(0, 0, -200, 0), **registers(1, 300, -200, 0),
                          **at(1, 300, -200, 0), **simulated(0, 1), 'OA0': 1, 'o0x': 9})
        self.assertGreaterEqual(new[0, 'qw'], 0)
        self.assertAlmostEqual(math.hypot(*(new[0, 'q' + k] for k in 'wxyz')), 1, places=5)
        self.assertLess(new[0, 'qx'], 0)                    # the same rotation, the other sign

    def test_a_wake_flag_restarts_the_count(self):
        M = model([{'r': 10}])
        still = {**registers(0, 0, -200, 0), **at(0, 0, -200, 0), **simulated(0), 'SC0': 2}
        new, v = step(M, {**still, 'ps': 1}, wake='ps')   # (css-fps: a rift shot, on a pass that also simulates)
        self.assertEqual(float(v['NSC0']), 0)

    def test_reset_restores_the_initial_state(self):
        M = model([{'r': 10}])
        new, v = step(M, {**registers(0, 0, -200, 0, vy=100), **at(0, 0, -200 + 103 * H, 0), **simulated(0),
                          'rst': 1, 'ix0': 5, 'ivy0': 0, 'isc0': 1})
        self.assertEqual(float(v['Nx0']), 5)
        self.assertEqual(float(v['Nvy0']), 0)
        self.assertEqual(float(v['NSC0']), 1)


if __name__ == '__main__':
    unittest.main()
