import unittest

from cssgraph import FLAG, INTEGER, NUMBER, Program, Vec3, abs_, clamp, cross, dot, flag, max_, min_, mod, relu, round_, \
    sign, sqrt, where
from cssgraph.css import to_css


def inputs(*names):
    p = Program()
    return [p.input(n) for n in names]


class Simplify(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.c = inputs('a', 'b', 'c')

    def test_order_survives_gc(self):
        # a product's factors are ordered by the nodes' ids; a node freed and built again keeps its first id, so the
        # order follows the order the program first built its nodes in, not the garbage collector's timing
        import gc
        a, b = self.a, self.b
        first = to_css((b + 5) * (a + 1))         # b + 5 built first: it comes first
        gc.collect()                              # (both sums freed)
        a1 = a + 1                                # now built in the other order
        self.assertEqual(to_css(a1 * (b + 5)), first)

    def test_hash_consing(self):
        a, b = self.a, self.b
        self.assertIs(a * b + 1, a * b + 1)
        self.assertIs(a * b, b * a)

    def test_like_terms_merge_and_cancel(self):
        a, b = self.a, self.b
        self.assertEqual(to_css(a + 2 * a), '3 * var(--a)')
        self.assertEqual(to_css(a * b - b * a), '0')
        self.assertEqual(to_css((a + 1) - a), '1')

    def test_a_constant_times_a_sum_stays_factored(self):
        a, b = self.a, self.b
        self.assertEqual(to_css(22 * (a * b + b + 1)), '22 * (var(--a) * var(--b) + var(--b) + 1)')
        self.assertEqual(to_css((a + b) * 22 + a), '22 * (var(--a) + var(--b)) + var(--a)')
        self.assertEqual(to_css(-(a + b)), '-1 * var(--a) - var(--b)')   # -1 distributes: as short, and cancels
        self.assertEqual(to_css(a - (a + b)), '-1 * var(--b)')
        self.assertEqual(to_css(3 * (2 * a)), '6 * var(--a)')
        # a constant and one term too: 1e9 - 1e9 * b beside a small a loses a where calc() is float32 (Firefox)
        self.assertEqual(to_css(a + (1 - b) * 1000000000), 'var(--a) + 1000000000 * (1 - var(--b))')

    def test_constants_become_coefficients(self):
        a, b = self.a, self.b
        self.assertEqual(to_css(2 * a / 4), '0.5 * var(--a)')
        self.assertEqual(to_css(a * 3 * b), '3 * var(--a) * var(--b)')
        self.assertEqual(to_css(0 * a + b), 'var(--b)')
        self.assertEqual(to_css(a * 1), 'var(--a)')

    def test_folding(self):
        self.assertEqual(to_css(clamp(0, 5, 3)), '3')
        self.assertEqual(to_css(mod(-1, 3)), '2')  # takes the divisor's sign
        self.assertEqual(to_css(round_(2.5)), '3')
        self.assertEqual(to_css(round_(-2.5)), '-2')  # halves round up
        self.assertEqual(to_css(round_(7, 5, 'down')), '5')
        self.assertEqual(to_css(sign(-3)), '-1')

    def test_abs_of_a_scaled_term(self):
        self.assertEqual(to_css(abs_(-1 * self.a)), 'abs(var(--a))')
        self.assertEqual(to_css(abs_(-2 * self.a)), '2 * abs(var(--a))')

    def test_constant_divisions_stay_exact(self):
        self.assertEqual(to_css(self.a / 10), 'var(--a) / 10')   # 0.1 * a would differ in the last bit
        self.assertEqual(to_css(self.a / 4), '0.25 * var(--a)')   # a power of two: exact either way

    def test_unfoldable_constant_stays(self):
        self.assertEqual(to_css(sqrt(-1)), 'sqrt(-1)')

    def test_division_by_zero_constant(self):
        with self.assertRaises(ZeroDivisionError):
            self.a / 0

    def test_min_max_flatten(self):
        a, b = self.a, self.b
        self.assertEqual(to_css(max_(0, max_(a, b), a)), 'max(0, var(--a), var(--b))')
        self.assertEqual(to_css(min_(3, a, 1)), 'min(1, var(--a))')
        self.assertIs(max_(a), a)

    def test_no_truth_value(self):
        with self.assertRaises(TypeError):
            if self.a > self.b:
                pass
        with self.assertRaises(TypeError):
            max(self.a, self.b)


class Kinds(unittest.TestCase):
    def setUp(self):
        self.a, self.b = inputs('a', 'b')

    def test_comparisons_are_flags(self):
        f = self.a > self.b
        self.assertEqual(f.kind, FLAG)
        self.assertEqual(to_css(f), 'sign(max(0, var(--a) - var(--b)))')
        self.assertEqual(to_css(self.a > 0.5), 'sign(max(0, var(--a) - 0.5))')

    def test_flag_logic(self):
        f, g = self.a > 0, self.b > 0
        self.assertEqual((~f).kind, FLAG)
        self.assertEqual((f & g).kind, FLAG)
        self.assertEqual((f | g).kind, FLAG)
        with self.assertRaises(TypeError):
            ~self.a
        self.assertEqual(flag(self.a).kind, FLAG)

    def test_where(self):
        f = self.a > 0
        self.assertEqual(to_css(where(f, self.b, 0)), 'var(--b) * sign(max(0, var(--a)))')
        self.assertIs(where(f, self.b, self.b), self.b)

    def test_integer_arithmetic(self):
        p = Program()
        i, j = p.input('i', INTEGER), p.input('j', INTEGER)
        self.assertEqual((i + 2 * j).kind, INTEGER)
        self.assertEqual((i / 2).kind, NUMBER)
        self.assertEqual(relu(i).kind, INTEGER)


class Vectors(unittest.TestCase):
    def test_dot_cross(self):
        a, b = inputs('a', 'b')
        v = Vec3(a, b, 0)
        self.assertEqual([to_css(c) for c in cross(v, v)], ['0', '0', '0'])
        self.assertEqual(to_css(dot(v, Vec3(1, 2, 3))), 'var(--a) + 2 * var(--b)')
        self.assertEqual([to_css(c) for c in (v - v)], ['0', '0', '0'])
        with self.assertRaises(TypeError):
            v * v
        self.assertEqual([to_css(c) for c in a * Vec3(1, b, 0)], ['var(--a)', 'var(--a) * var(--b)', '0'])


if __name__ == '__main__':
    unittest.main()
