"""The ported pick ray, run in Python through cssgraph's backend."""
import math
import unittest

from solver.ray import BESIDE, MISS, ray_cast
from solver.tests.model import evaluate_model, model

ORIGIN = ('var(--ox)', 'var(--oy)', 'var(--oz)')
DIRECTION = ('var(--dx)', 'var(--dy)', 'var(--dz)')


def cast(bodies, positions, ray, pad=None, **inputs):
    """Cast the ray ((ox, oy, oz), (dx, dy, dz)) from the bodies' current positions, with a finger's half width `pad`; each body's t."""
    M = model(bodies)
    t, _ = ray_cast(M, ORIGIN, DIRECTION, ('pick', 1), pad=None if pad is None else 'var(--pad)')
    given = {'pick': 1, 'pad': pad or 0, **inputs}
    for i, pos in enumerate(positions):
        given.update({f'{a.upper()}{i}': v for a, v in zip('xyz', pos)})
    for k, a in enumerate('xyz'):
        given.update({f'o{a}': ray[0][k], f'd{a}': ray[1][k]})
    values = evaluate_model(M, given)['L0']
    return {i: values[e.value.name] for i, e in t.items()}


class Ray(unittest.TestCase):
    def test_a_sphere_is_hit_at_its_near_side(self):
        t = cast([{'r': 10}], [(0, 0, 100)], ((0, 0, 0), (0, 0, 1)))
        self.assertAlmostEqual(t[0], 90, places=4)

    def test_a_ray_beside_a_sphere_misses(self):
        t = cast([{'r': 10}], [(20, 0, 100)], ((0, 0, 0), (0, 0, 1)))
        self.assertEqual(t[0], MISS)

    def test_a_sphere_behind_the_ray_misses(self):
        t = cast([{'r': 10}], [(0, 0, -100)], ((0, 0, 0), (0, 0, 1)))
        self.assertEqual(t[0], MISS)

    def test_a_box_is_hit_at_its_face(self):
        t = cast([{'box': (10, 5, 5)}], [(0, 0, 100)], ((0, 0, 0), (0, 0, 2)))
        self.assertAlmostEqual(t[0], 47.5, places=4)    # (direction length 2)

    def test_a_turned_box_is_hit_at_its_corner_side(self):
        # turned 45° about y: its 10-wide face's corner points at the ray, at 100 - 10√2 for half extents (10, 5, 10)
        t = cast([{'box': (10, 5, 10)}], [(0, 0, 100)], ((0, 0, 0), (0, 0, 1)), OB0=math.tan(math.pi / 16))
        self.assertAlmostEqual(t[0], 100 - 10 * math.sqrt(2), places=3)

    # ---- a finger's width (pad): a body the ray misses by less comes after every body it hits, the closest first
    def test_a_finger_beside_a_sphere_has_the_gap(self):
        beside = lambda x, pad: cast([{'r': 10}], [(x, 0, 100)], ((0, 0, 0), (0, 0, 2)), pad)[0]
        self.assertAlmostEqual(beside(20, 15), BESIDE + 10, places=4)
        self.assertAlmostEqual(beside(12, 15), BESIDE + 2, places=4)
        self.assertEqual(beside(26, 15), MISS)
        self.assertEqual(beside(20, 0), MISS)               # (the mouse)
        self.assertAlmostEqual(beside(0, 15), 45, places=4)     # (a hit is one, as without it)

    def test_a_finger_beside_a_box_has_the_gap_to_its_outline(self):
        beside = lambda pos, pad=15, **turn: cast([{'box': (20, 5, 8)}], [pos], ((0, 0, 0), (0, 0, 1)), pad, **turn)[0]
        self.assertAlmostEqual(beside((26, 0, 100)), BESIDE + 6, places=3)      # past an end
        self.assertAlmostEqual(beside((0, 9, 100)), BESIDE + 4, places=3)       # over a side
        self.assertAlmostEqual(beside((26, 9, 100)), BESIDE + 6, places=3)      # past a corner: the larger of the two
        self.assertEqual(beside((0, 21, 100)), MISS)
        # turned a quarter about z it is 5 wide and 20 high
        self.assertAlmostEqual(beside((9, 0, 100), OC0=math.tan(math.pi / 8)), BESIDE + 4, places=2)

    def test_a_body_that_is_hit_comes_before_one_beside_the_finger(self):
        t = cast([{'r': 10}, {'box': (10, 10, 10)}], [(11, 0, 60), (0, 0, 900)], ((0, 0, 0), (0, 0, 1000)), 15)
        self.assertLess(t[1], t[0])


if __name__ == '__main__':
    unittest.main()
