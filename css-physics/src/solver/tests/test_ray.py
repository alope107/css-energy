"""The ported pick ray, run in Python through cssgraph's backend."""
import math
import unittest

from solver.ray import MISS, ray_cast
from solver.tests.model import evaluate_model, model

ORIGIN = ('var(--ox)', 'var(--oy)', 'var(--oz)')
DIRECTION = ('var(--dx)', 'var(--dy)', 'var(--dz)')


def cast(bodies, positions, ray, **inputs):
    """Cast the ray ((ox, oy, oz), (dx, dy, dz)) from the bodies' current positions; each body's t."""
    M = model(bodies)
    t, _ = ray_cast(M, ORIGIN, DIRECTION, ('pick', 1))
    given = {'pick': 1, 'QW0': 1, 'QW1': 1, **inputs}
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
        s = math.sin(math.pi / 8)
        t = cast([{'box': (10, 5, 10)}], [(0, 0, 100)], ((0, 0, 0), (0, 0, 1)), QW0=math.cos(math.pi / 8), QY0=s)
        self.assertAlmostEqual(t[0], 100 - 10 * math.sqrt(2), places=3)


if __name__ == '__main__':
    unittest.main()
