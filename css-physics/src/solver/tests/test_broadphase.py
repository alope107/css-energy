"""The ported broadphase, run in Python through cssgraph's backend: no browser."""
import unittest

from solver.broadphase import broadphase
from solver.settings import LOOK
from solver.tests.model import at, evaluate_model, model

STEP = 1 / 90   # the model's


def run(M, inputs, planes=('F',)):
    groups = broadphase(M, planes=planes)
    return groups, evaluate_model(M, inputs)['L0']


class Flags(unittest.TestCase):
    def test_box_on_the_floor(self):
        M = model([{'box': (10, 10, 10)}])
        _, v = run(M, {**at(0, 0, -9.5, 0), 'ac0': 1})
        self.assertEqual(v['nw0F'], 1)
        _, v = run(model([{'box': (10, 10, 10)}]), {**at(0, 0, -10.5, 0), 'ac0': 1})
        self.assertEqual(v['nw0F'], 0)

    def test_two_spheres_exactly(self):
        for gap, near in ((19.9, 1), (20.1, 0)):
            groups, v = run(model([{'r': 10}, {'r': 10}]), {**at(0, 0, -50, 0), **at(1, gap, -50, 0), 'ac0': 1},
                            planes=())
            self.assertTrue(groups[0].exact)
            self.assertEqual(v['np0_1'], near, gap)

    def test_a_pair_with_a_box_uses_bounding_radii_and_margin(self):
        reach = 300 ** 0.5 + 10 + 3.0
        for gap, near in ((reach - 0.1, 1), (reach + 0.1, 0)):
            _, v = run(model([{'box': (10, 10, 10)}, {'r': 10}]), {**at(0, 0, -50, 0), **at(1, gap, -50, 0), 'ac1': 1},
                       planes=())
            self.assertEqual(v['np0_1'], near, gap)

    def test_a_flag_needs_a_simulated_body(self):
        _, v = run(model([{'r': 10}, {'r': 10}]), {**at(0, 0, -50, 0), **at(1, 5, -50, 0)}, planes=())
        self.assertEqual(v['np0_1'], 0)


class Digests(unittest.TestCase):
    def test_a_dozing_body_notices_an_awake_neighbour(self):
        M = model([{'r': 10}, {'r': 10}, {'r': 10}])
        near = {**at(0, 0, -50, 0), **at(1, 15, -50, 0), **at(2, 500, -50, 0)}
        flags = {'ac0': 1, 'as1': 1, 'as2': 1, 'mix': 1, 'mf0': 1}
        _, v = run(M, {**near, **flags}, planes=())
        self.assertEqual(v['nb1'], 1)   # near awake body 0
        self.assertEqual(v['pk1'], 1)   # which is moving
        self.assertEqual(v['nb2'], 0)   # too far

    def test_a_dozing_body_wakes_before_a_fast_one_hits_it(self):
        ahead = 900 * LOOK * STEP   # (how far body 0 comes)
        for speed, gap, wakes in ((900, ahead - 0.1, 1), (900, ahead + 0.1, 0), (-900, 0.1, 0)):
            for sleeper, reach in (({'r': 10}, 20), ({'box': (10, 10, 10)}, 300 ** 0.5 + 10 + 3.0)):
                _, v = run(model([{'r': 10}, sleeper]),
                           {**at(0, 0, -50, 0), **at(1, reach + gap, -50, 0), 'v0x': speed,
                            'ac0': 1, 'as1': 1, 'mix': 1, 'mf0': 1, 'fa0': 1}, planes=())
                self.assertEqual((v['pk1'], v['np0_1']), (wakes, 0), (speed, gap, sleeper))   # (no contact yet)


if __name__ == '__main__':
    unittest.main()
