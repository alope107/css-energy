"""The ported broadphase, run in Python through cssgraph's backend: no browser."""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from rigid3d import Gen, register_body_flags  # noqa: E402
from solver.bridge import Bridge  # noqa: E402
from solver.broadphase import broadphase  # noqa: E402
from cssgraph import evaluate  # noqa: E402

FLOOR = {'F': ((0, -1, 0), (0, 0, 0))}   # y points down: a body above the floor has y < 0
IDENTITY = [('1', '0', '0'), ('0', '1', '0'), ('0', '0', '1')]


def model(bodies):
    """A model of the given bodies ({'box': half extents} or {'r': radius}), positions as inputs --p<i>x…"""
    M = SimpleNamespace(g=Gen(), PLANES=FLOOR, WALLS={}, WX=0, WZ=0, MARGIN=3.0, BODIES=[], B={})
    register_body_flags(M.g, len(bodies))   # (the gates' flags are <integer>s, as gen3d.py registers them)
    for name in ('mix', 'anyrd'):
        M.g.reg(name, syntax='<integer>')
    for i, b in enumerate(bodies):
        box = 'box' in b
        M.BODIES.append(dict(k='box', h=b['box'], R=sum(h * h for h in b['box']) ** 0.5) if box
                        else dict(k='sph', r=b['r'], R=b['r']))
        M.B[i] = dict(p=tuple(f'var(--p{i}{c})' for c in 'xyz'))
        if box:
            M.B[i]['col'] = IDENTITY
    return M


def run(M, inputs, planes=('F',)):
    groups = broadphase(M, planes=planes)
    p = Bridge.of(M).program
    p.export(*(prop.leaf for prop in p.props.values() if not prop.is_input))
    defaults = {prop.name: 0 for prop in p.props.values() if prop.is_input}
    return groups, evaluate(p.lower(), {**defaults, **inputs})['L0']


def at(i, x, y, z):
    return {f'p{i}x': x, f'p{i}y': y, f'p{i}z': z}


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


if __name__ == '__main__':
    unittest.main()
