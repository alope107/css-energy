"""The registers' orientation (solver/orient.py, MRP) through cssgraph's backend: it rebuilds the quaternion it stored
(quat_lets), and turns an unnormalized quaternion of either sign into the same 3 values (from_quat)."""
import math
import unittest
from types import SimpleNamespace

from cssgraph import evaluate

from rigid3d import Gen
from solver import flags, orient
from solver.bridge import Bridge

# unit quaternions (w >= 0): identity, upside down (w = 0, any yaw), a near-gimbal yaw of 90°, a general one
QS = [(1, 0, 0, 0), (0, 1, 0, 0), (0, 0.6, 0, 0.8), (math.sqrt(0.5), 0, math.sqrt(0.5), 0), (0.5, 0.5, -0.5, 0.5),
      (0.5, -0.5, 0.5, 0.5), (0.9, 0.1, -0.3, 0.2), (0.001, 0.3, 0.9, -0.2)]


def unit(q):
    s = math.sqrt(sum(c * c for c in q))
    return tuple(c / s for c in q)


class Orient(unittest.TestCase):
    def test_round_trip(self):
        for q in map(unit, QS):
            with self.subTest(q=q):
                M = SimpleNamespace(g=Gen(), N=1)
                for fl in orient.FIELDS:
                    M.g.reg(f'{fl.upper()}0')
                br = Bridge.of(M)
                flags.stages(br)
                p = br.program
                with p.stage('LS'):
                    for k, e in zip('wxyz', orient.quat_lets(br, 0, 'c')):
                        p.export(p.let(f'out{k}', e, keep=True))
                    # 3 × -q: from_quat is scale- and sign-invariant
                    for fl, e in zip(orient.FIELDS, orient.from_quat(p, 'f', tuple(-3 * c for c in q), 3)):
                        p.export(p.let(f'enc{fl}', e, keep=True))
                ls = evaluate(p.lower(), dict(zip((f'{fl.upper()}0' for fl in orient.FIELDS), orient.encode(q))))['LS']
                # the same rotation: q or -q (var() keeps 6 significant digits)
                for name, back, places in (('quat_lets', [ls[f'out{k}'] for k in 'wxyz'], 5),
                                           ('from_quat', orient.decode([ls[f'enc{fl}'] for fl in orient.FIELDS]), 5),
                                           ('the Python model', orient.decode(orient.encode(q)), 9)):
                    self.assertAlmostEqual(abs(sum(a * b for a, b in zip(back, q))), 1, places=places, msg=name)


if __name__ == '__main__':
    unittest.main()
