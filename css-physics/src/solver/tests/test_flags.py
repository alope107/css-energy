"""#LS and #LT (solver/flags.py) through cssgraph's backend: the state read back, who is awake, whether a pass steps."""
import unittest
from types import SimpleNamespace

from cssgraph import evaluate

from rigid3d import Gen, register_body_flags
from solver import flags
from solver.bridge import Bridge
from solver.tests.model import FIELDS

SLEEP_K = 45
STEP = 1 / 90


def run(n, inputs):
    """{'LS': {…}, 'LT': {…}} for n bodies, the inputs given (others 0); reset (rst) wakes every body."""
    M = SimpleNamespace(g=Gen(), N=n)
    register_body_flags(M.g, n)
    br = Bridge.of(M)
    flags.stages(br)
    flags.read_back(br, n, FIELDS, SLEEP_K, lambda i: [br.flag('rst')])
    flags.step_flags(br, n, STEP)
    p = br.program
    names = {prop.name for prop in p.props.values() if prop.is_input}
    return evaluate(p.lower(), {**{name: 0 for name in names}, **inputs})


def banked(seconds):
    """the clock 10 s in, the last step `seconds` ago, nothing banked"""
    return {'now': 10, 'TP': 10 - seconds, 'DB': 0}


class Flags(unittest.TestCase):
    def test_who_steps(self):
        # body 0 still for 45 passes (awake, ready to sleep), body 1 for 50 (asleep), body 2 just moved
        v = run(3, {'SC0': 45, 'SC1': 50, 'SC2': 1, **banked(0.02)})   # (more than a step since the last)
        ls, lt = v['LS'], v['LT']
        self.assertEqual([ls[f'aw{i}'] for i in range(3)], [1, 0, 1])
        self.assertEqual([ls[f'mf{i}'] for i in range(3)], [0, 0, 1])
        self.assertEqual((ls['any'], lt['live']), (1, 1))
        self.assertEqual([lt[f'ac{i}'] for i in range(3)], [1, 0, 1])
        self.assertEqual([lt[f'as{i}'] for i in range(3)], [0, 1, 0])   # (the sleeper checks whether to wake)
        self.assertEqual([lt[f'rd{i}'] for i in range(3)], [1, 0, 0])
        self.assertEqual((lt['mix'], lt['anyrd']), (1, 1))
        self.assertAlmostEqual(lt['NDB'], 0.02 - round(STEP, 9), places=6)   # (what's left is banked)

    def test_fast_only_while_something_sleeps(self):
        moving = {'SC0': 0, 'VX0': 900, 'SC1': 0, 'VY1': 10, **banked(0.02)}
        lt = run(3, {**moving, 'SC2': 50})['LT']
        self.assertEqual([lt[f'fa{i}'] for i in range(3)], [1, 0, 0])
        self.assertEqual(run(3, {**moving, 'SC2': 0})['LT']['fa0'], 0)

    def test_no_step_without_time(self):
        lt = run(2, {'SC0': 1, 'SC1': 1, **banked(0.001)})['LT']
        self.assertEqual((lt['live'], lt['ac0'], lt['ac1'], lt['mix']), (0, 0, 0, 0))
        self.assertAlmostEqual(lt['NDB'], 0.001, places=6)
        self.assertEqual(lt['NTP'], 10)

    def test_no_step_twice_at_one_time(self):
        # a frame's second pass has the first one's time, which comes back from its register up to 1.6e-6 s off, either way:
        # above it, the time since the last step wrapped round to 100 s, and every frame stepped twice (in the first second
        # of the clock's 100, where the 6 digits of a var() are fine enough to tell)
        for off in (-1.6e-6, 0, 1.6e-6):
            lt = run(2, {'SC0': 1, 'SC1': 1, 'now': 0.5, 'TP': 0.5 + off, 'DB': 0.004})['LT']
            self.assertEqual((lt['live'], lt['ac0']), (0, 0), off)
            self.assertAlmostEqual(lt['NDB'], 0.004, places=5)
        # (and over the clock's wrap at 100 s)
        lt = run(2, {'SC0': 1, 'SC1': 1, 'now': 0.01, 'TP': 99.99, 'DB': 0})['LT']
        self.assertAlmostEqual(lt['raw'], 0.02, places=6)
        self.assertEqual(lt['live'], 1)

    def test_reset_wakes_everything(self):
        ls = run(2, {'SC0': 50, 'SC1': 50, 'rst': 1, **banked(0.006)})['LS']
        self.assertEqual((ls['aw0'], ls['aw1']), (1, 1))


if __name__ == '__main__':
    unittest.main()
