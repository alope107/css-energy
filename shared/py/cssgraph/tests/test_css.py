import unittest

import csslabel
from cssgraph import Program, atan2, max_, stylesheet
from cssgraph.css import number, rule, to_css, value


class Numbers(unittest.TestCase):
    def test_no_exponents(self):
        self.assertEqual(number(1e-9), '0.000000001')
        self.assertEqual(number(2.0), '2')
        self.assertEqual(number(-0.0), '0')
        self.assertEqual(number(0.1), '0.1')
        self.assertEqual(number(1e20), '100000000000000000000')


class Expressions(unittest.TestCase):
    def setUp(self):
        p = Program()
        self.a, self.b, self.c = p.input('a'), p.input('b'), p.input('c')

    def test_signs(self):
        a, b = self.a, self.b
        self.assertEqual(to_css(1 - a), '1 - var(--a)')
        self.assertEqual(to_css(a - 1), 'var(--a) - 1')
        self.assertEqual(to_css(-a), '-1 * var(--a)')
        self.assertEqual(to_css(-2 * a + b), '-2 * var(--a) + var(--b)')
        self.assertEqual(to_css(b - 2 * a), 'var(--b) - 2 * var(--a)')

    def test_parentheses(self):
        a, b, c = self.a, self.b, self.c
        self.assertEqual(to_css((a + 1) * b), 'var(--b) * (var(--a) + 1)')  # factors in creation order
        self.assertEqual(to_css(a / (b + c)), 'var(--a) / (var(--b) + var(--c))')
        self.assertEqual(to_css(a / (b * c)), 'var(--a) / var(--b) / var(--c)')
        self.assertEqual(to_css(1 / b), '1 / var(--b)')
        self.assertEqual(to_css(-(a * b) / (a + b)), '-1 * var(--a) * var(--b) / (var(--a) + var(--b))')

    def test_declaration_values(self):
        self.assertEqual(value(self.a), 'var(--a)')
        self.assertEqual(value(max_(0, self.a)), 'max(0, var(--a))')
        self.assertEqual(value(self.a + 1), 'calc(var(--a) + 1)')
        # (atan2() / 1rad isn't one function call: bare, the declaration is invalid; css-fps's camera lost its turn)
        self.assertEqual(value(atan2(self.a, 1)), 'calc((atan2(var(--a), 1) / 1rad))')

    def test_integer_declarations_round_through_calc(self):
        # a bare var() is invalid in an <integer> once its value serializes as 1.04858e+06 (or 2.5)
        self.assertEqual(value(self.a, '<integer>'), 'calc(var(--a))')
        self.assertEqual(value(max_(0, self.a), '<integer>'), 'max(0, var(--a))')


class Sheets(unittest.TestCase):
    def build(self):
        p = Program()
        a = p.input('a')
        with p.stage('first', '#L0'):
            f = p.let('f', a > 1)
            with p.section('Odd'):
                g = p.let('g', a * a, keep=True)
        with p.stage('second', '#L1'), p.when(f):
            x = p.let('x', g + a)
        p.export(x)
        return p.lower()

    def test_labelled(self):
        css = stylesheet(self.build(), 'test.py')
        titles = [t for _, _, t in csslabel.outline(css)]
        self.assertEqual(titles, ['Registered properties', 'first', 'Odd', 'stage first', 'second'])
        self.assertIn("@property --f{syntax:'<integer>';inherits:false;initial-value:0}", css)

    def test_gates_outside_0_255_compare_with_calc(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            i = p.let('i', a * 100, kind='integer')
        with p.stage('two', '#L1'), p.when(i, 300):
            p.export(p.let('x', a + 1))
        gated = next(r for r in p.lower().rules if r.gate)
        self.assertTrue(rule(gated).startswith('@container style(--i: calc(300)){'))

    def test_gate_query_is_pluggable(self):
        sheet = self.build()
        gated = next(r for r in sheet.rules if r.gate)
        self.assertEqual(rule(gated), '@container style(--f: 1){#L1{--x:calc(var(--g) + var(--a))}}')
        named = rule(gated, lambda g, st: f'owner style(--{g.prop.name}: 1)')
        self.assertTrue(named.startswith('@container owner style(--f: 1){'))


if __name__ == '__main__':
    unittest.main()
