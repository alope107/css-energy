"""The registers' orientation encodings (solver/orient.py) through cssgraph's backend: each rebuilds the quaternion it
stored (quat_lets), and turns an unnormalized quaternion of either sign into the same 3 values (from_quat)."""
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
    def setUp(self):
        self.saved = orient.ORIENT, orient.FIELDS

    def tearDown(self):
        orient.ORIENT, orient.FIELDS = self.saved

    def program(self, name):
        orient.ORIENT = name
        orient.FIELDS = ('qx', 'qy', 'qz') if name == 'quat' else ('oa', 'ob', 'oc')
        M = SimpleNamespace(g=Gen(), N=1)
        for fl in orient.FIELDS:
            M.g.reg(f'{fl.upper()}0')
        br = Bridge.of(M)
        flags.stages(br)
        return br

    def test_round_trip(self):
        for name in ('quat', 'euler', 'rotvec', 'mrp'):
            for q in QS:
                q = unit(q)
                with self.subTest(name=name, q=q):
                    br = self.program(name)
                    p = br.program
                    with p.stage('LS'):
                        back = orient.quat_lets(br, 0, 'c')
                        for k, e in zip('wxyz', back):
                            p.export(p.let(f'out{k}', e, keep=True))
                        # 3 × -q: from_quat is scale- and sign-invariant
                        raw = tuple(-3 * c for c in q)
                        for fl, e in zip(orient.FIELDS, orient.from_quat(p, 'f', raw, 3)):
                            p.export(p.let(f'enc{fl}', e, keep=True))
                    regs = dict(zip((f'{fl.upper()}0' for fl in orient.FIELDS), orient.encode(q)))
                    ls = evaluate(p.lower(), regs)['LS']
                    # the same rotation: q or -q (var() keeps 6 significant digits)
                    back = [ls[f'out{k}'] for k in 'wxyz']
                    self.assertAlmostEqual(abs(sum(a * b for a, b in zip(back, q))), 1, places=5)
                    again = orient.decode([ls[f'enc{fl}'] for fl in orient.FIELDS])
                    self.assertAlmostEqual(abs(sum(a * b for a, b in zip(again, q))), 1, places=5)
                    # and the Python model's encoding is one too
                    self.assertAlmostEqual(abs(sum(a * b for a, b in zip(orient.decode(orient.encode(q)), q))), 1, places=9)


if __name__ == '__main__':
    unittest.main()
