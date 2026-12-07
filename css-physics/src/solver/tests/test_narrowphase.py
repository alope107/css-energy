"""The ported narrowphase, run in Python through cssgraph's backend: one scenario per shape pair."""
import unittest

from solver.broadphase import broadphase
from solver.narrowphase import Narrowphase
from solver.tests.model import at, evaluate_model, model, simulated, value_of


def narrow(M, planes=('F',)):
    groups = [gr.legacy() for gr in broadphase(M, planes=planes)]
    return groups, Narrowphase(M).run(groups)


class Planes(unittest.TestCase):
    def test_sphere_on_the_floor(self):
        M = model([{'r': 10}])
        groups, out = narrow(M)
        v = evaluate_model(M, {**at(0, 0, -9.5, 0), **simulated(0)})
        (c,) = out.contacts['w0F']
        self.assertAlmostEqual(value_of(c.depth, v, M.sched.PLANE_LEV), 0.5)
        self.assertEqual([value_of(x, v, M.sched.PLANE_LEV) for x in c.normal], [0, -1, 0])

    def test_box_on_the_floor_soft_patch(self):
        M = model([{'box': (10, 10, 10)}])
        groups, out = narrow(M)
        v = evaluate_model(M, {**at(0, 0, -9.5, 0), **simulated(0)})
        (c,) = out.contacts['w0F']
        lev = M.sched.PLANE_LEV
        self.assertAlmostEqual(value_of(c.depth, v, lev), 0.5)
        # resting flat: the patch is under the centre
        self.assertEqual([round(value_of(x, v, lev), 9) for x in c.offset], [0, 10, 0])

    def test_box_corners(self):
        M = model([{'box': (10, 10, 10)}], patch_plane='even')
        groups, out = narrow(M)
        v = evaluate_model(M, {**at(0, 0, -9.5, 0), **simulated(0)})
        depths = sorted(round(value_of(c.depth, v, M.sched.PLANE_LEV), 9) for c in out.contacts['w0F'])
        self.assertEqual(depths, [-19.5] * 4 + [0.5] * 4)   # the four bottom corners are 0.5 deep


class Pairs(unittest.TestCase):
    def test_two_spheres(self):
        M = model([{'r': 10}, {'r': 10}])
        groups, out = narrow(M, planes=())
        v = evaluate_model(M, {**at(0, 0, -50, 0), **at(1, 18, -50, 0), **simulated(0)})
        (c,) = out.contacts['p0_1']
        lev = M.sched.PAIR_LEV[(0, 1)]
        self.assertAlmostEqual(value_of(c.depth, v, lev), 2)
        self.assertEqual([round(value_of(x, v, lev), 9) for x in c.normal], [-1, 0, 0])   # from 1 towards 0

    def test_sphere_resting_on_a_box(self):
        M = model([{'box': (10, 10, 10)}, {'r': 5}])
        groups, out = narrow(M, planes=())
        v = evaluate_model(M, {**at(0, 0, -50, 0), **at(1, 0, -64, 0), **simulated(1)})
        self.assertEqual(v['L1']['tcp0_1'], 1)   # 4 above the top face, radius 5
        (c,) = out.contacts['p0_1']
        lev = M.sched.PAIR_LEV[(0, 1)]
        self.assertAlmostEqual(value_of(c.depth, v, lev), 1)
        self.assertEqual([round(value_of(x, v, lev), 9) for x in c.normal], [0, -1, 0])   # up, out of the box

    def test_sphere_beside_a_box_not_touching(self):
        M = model([{'box': (10, 10, 10)}, {'r': 5}])
        narrow(M, planes=())
        v = evaluate_model(M, {**at(0, 0, -50, 0), **at(1, 0, -66, 0), **simulated(1)})
        self.assertEqual(v['L1']['tcp0_1'], 0)

    def test_stacked_boxes(self):
        M = model([{'box': (10, 10, 10)}, {'box': (10, 10, 10)}])
        groups, out = narrow(M, planes=())
        v = evaluate_model(M, {**at(0, 0, -10, 0), **at(1, 3, -29, 0), **simulated(0, 1)})
        self.assertEqual(v['L1']['p0_1ov'], 1)
        self.assertEqual(v['L1']['p0_1uA'] + v['L1']['p0_1uB'], 1)   # exactly one reference face
        lev = M.sched.PAIR_LEV[(0, 1)]
        face = out.faces['p0_1'][0 if v['L1']['p0_1uA'] else 1]
        live = [c for c in out.contacts['p0_1'] if c.face is face and value_of(c.active, v, lev) == 1]
        self.assertEqual(len(live), 4)   # the incident box's four corners in the overlap
        self.assertEqual({round(value_of(c.depth, v, lev), 9) for c in live}, {1})


if __name__ == '__main__':
    unittest.main()
