import math
import unittest

from cssgraph import ANY, INTEGER, EvaluationError, Program, stylesheet, var_or, abs_, clamp, evaluate, max_, min_, mod, round_, sin, sqrt
from cssgraph.evaluate import through_var


class Model(unittest.TestCase):
    def test_gate_reads_the_parent(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            f = p.let('f', a > 1)
        with p.stage('two', '#L1'), p.when(f):
            x = p.let('x', a * 10)
        p.export(x)
        sheet = p.lower()
        self.assertEqual(evaluate(sheet, {'a': 2})['two']['x'], 20)
        self.assertEqual(evaluate(sheet, {'a': 0.5})['two']['x'], 0)  # never declared: the initial value

    def test_undeclared_inherits_or_resets(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            kept = p.let('kept', a + 1)
            local = p.let('local', a + 2, keep=True)
        with p.stage('two', '#L1'):
            p.export(p.let('y', kept * 2))
        v = evaluate(p.lower(), {'a': 1})
        self.assertEqual(v['two']['kept'], 2)   # read on a later stage: inherits
        self.assertEqual(v['two']['local'], 0)  # read nowhere below: not inherited

    def test_late_alternative(self):
        """A property declared again on a later stage, under a gate: below that stage the newer value wins."""
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            r = p.let('r', a * 2)
            late = p.let('late', a > 5)
        with p.stage('two', '#L1'), p.when(late):
            p.let('r', a * 3)
        with p.stage('three', '#L2'):
            p.export(p.let('out', r + 0.5))
        sheet = p.lower()
        self.assertEqual(evaluate(sheet, {'a': 1})['three']['out'], 2.5)
        self.assertEqual(evaluate(sheet, {'a': 10})['three']['out'], 30.5)

    def test_six_significant_digits_through_var(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            x = p.let('x', a + 1048575, keep=True)
            p.export(p.let('y', x + 0.5))
        v = evaluate(p.lower(), {'a': 0})['s']
        self.assertEqual(v['x'], 1048575)     # the computed value is exact
        self.assertEqual(v['y'], 1048580.5)   # var(--x) substitutes 1.04858e+06
        self.assertEqual(through_var(1 / 3), 0.333333)

    def test_integer_rounds_halves_up(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.export(p.let('i', a / 2, kind=INTEGER))
        self.assertEqual(evaluate(p.lower(), {'a': 5})['s']['i'], 3)
        self.assertEqual(evaluate(p.lower(), {'a': -5})['s']['i'], -2)

    def test_nan_becomes_zero(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.export(p.let('x', sqrt(a)), p.let('y', a / a))
        v = evaluate(p.lower(), {'a': -1})['s']
        self.assertEqual(v['x'], 0)
        self.assertEqual(evaluate(p.lower(), {'a': 0})['s']['y'], 0)

    def test_overlapping_gates_are_an_error(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('one', '#L0'):
            f, g = p.let('f', a > 0), p.let('g', b > 0)
        with p.stage('two', '#L1'):
            with p.when(f):
                x = p.let('x', a)
            with p.when(g):
                p.let('x', b)
        p.export(x)
        sheet = p.lower()
        self.assertEqual(evaluate(sheet, {'a': 1, 'b': 0})['two']['x'], 1)
        with self.assertRaisesRegex(EvaluationError, 'two different applicable declarations'):
            evaluate(sheet, {'a': 1, 'b': 1})

    def test_an_overriding_gate_wins(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('one', '#L0'):
            f, g = p.let('f', a > 0), p.let('g', b > 0)
        with p.stage('two', '#L1'):
            with p.when(g, overrides=True):   # declared first, but its rule goes last
                x = p.let('x', b)
            with p.when(f):
                p.let('x', a)
                y = p.let('y', a * 2)
        p.export(x, y)
        sheet = p.lower()
        self.assertEqual([r.gate.prop.name for r in sheet.rules if r.stage.name == 'two'], ['f', 'g'])
        self.assertEqual(evaluate(sheet, {'a': 1, 'b': 0})['two']['x'], 1)
        self.assertEqual(evaluate(sheet, {'a': 1, 'b': 2})['two']['x'], 2)
        css = stylesheet(sheet, 'test')
        self.assertLess(css.index('style(--f: 1)'), css.index('style(--g: 1)'))

    def test_the_same_declaration_under_overlapping_gates(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('one', '#L0'):
            f, g = p.let('f', a > 0), p.let('g', b > 0)
        with p.stage('two', '#L1'):
            near = a + b
            for gate in (f, g):
                with p.when(gate):
                    x = p.let('x', near)
        p.export(x)
        self.assertEqual(evaluate(p.lower(), {'a': 1, 'b': 2})['two']['x'], 3)

    def test_unknown_input(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.export(p.let('x', a + 1))
        with self.assertRaises(EvaluationError):
            evaluate(p.lower(), {'nope': 1})


class Tokens(unittest.TestCase):
    """'*' properties and var() fallbacks: rigid3d's running totals (chrome/check.py checks the same in Chrome)."""

    def build(self):
        p = Program()
        a = p.input('a')
        with p.stage('zero', '#L0'):
            on = p.let('on', a > 2)
        K = p.prop('K', ANY)
        with p.stage('one', '#L1'), p.when(on):
            j = p.let('J', var_or(K, a) + 0.5)
        with p.stage('two', '#L2'), p.when(on):
            p.let('K', j, kind=ANY)
        with p.stage('three', '#L3'):
            plain = p.let('plain', K + 2)
            total = p.let('total', var_or(K, -1) * 2)
        p.export(plain, total)
        return p.lower()

    def test_declared(self):
        v = evaluate(self.build(), {'a': 3})['three']
        self.assertEqual(v['K'], 3.5)
        self.assertEqual((v['plain'], v['total']), (5.5, 7))

    def test_never_declared_uses_the_fallback(self):
        v = evaluate(self.build(), {'a': 1})['three']
        self.assertIsNone(v['K'])
        self.assertEqual(v['total'], -2)
        self.assertEqual(v['plain'], 0)   # a plain var() of it is invalid: as if undeclared

    def test_printing(self):
        css = stylesheet(self.build(), 'test.py')
        self.assertIn("@property --K{syntax:'*';inherits:true}", css)
        self.assertIn('--total:calc(2 * var(--K, -1))', css)


class ChromeFacts(unittest.TestCase):
    """What chrome/check.py found the model had to learn (DESIGN.md, "Numbers")."""

    def test_nan_propagates_through_min_max(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.export(p.let('x', max_(0, a / a) + 5))  # max(0, NaN) is NaN, so the whole calc() is 0
        self.assertEqual(evaluate(p.lower(), {'a': 0})['s']['x'], 0)

    def test_infinity_stored_as_double_max_read_as_float_max(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            inf = p.let('inf', 1 / a, keep=True)
            p.export(p.let('copy', abs_(inf)))
        v = evaluate(p.lower(), {'a': 0})['s']
        self.assertEqual(v['inf'], 1.7976931348623157e308)
        self.assertEqual(v['copy'], 3.4028234663852886e38)

    def test_negative_zero_reads_as_zero(self):
        self.assertEqual(math.copysign(1, through_var(-0.0)), 1)

    def test_sine_is_chromiums(self):
        # measured: Chrome's sin(1000) - math.sin(1000) = 6.21725e-15 (gfx::SinCosDegrees' range reduction)
        self.assertAlmostEqual((sin(1000).value - math.sin(1000)) * 1e18, 6217.25, delta=1)
        self.assertEqual(sin(math.pi).value, 0)  # 180 degrees exactly: the table's 0, not 1.2e-16

    def test_round_of_infinity_is_infinite(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.export(p.let('x', round_(1 / a, 1, 'up')))
        self.assertEqual(evaluate(p.lower(), {'a': 0})['s']['x'], 1.7976931348623157e308)


class TimeBudget(unittest.TestCase):
    """rigid3d.py's time_budget, written in cssgraph."""

    def build(self, step=0.01):
        p = Program()
        now, last, banked = p.input('now'), p.input('TP'), p.input('DB')
        with p.stage('budget', '#L0'):
            elapsed = p.let('raw', mod(now - last + 100, 100))  # --now wraps at 100 s
            avail = p.let('avail', min_(banked + elapsed, 0.05))
            live = p.let('live', avail > step / 2)
            spent = p.let('consE', live * step)
            p.export(live, p.let('NTP', now), p.let('NDB', clamp(0, avail - spent, 0.1)))
        return p

    def test_inlined_and_materialised_agree(self):
        p = self.build()
        for now, last, banked in [(3, 2.995, 0.001), (0.004, 99.99, 0), (50, 49, 0.2), (1, 1, 0)]:
            ins = {'now': now, 'TP': last, 'DB': banked}
            full = evaluate(p.lower(inline=False), ins)['budget']
            lean = evaluate(p.lower(), ins)['budget']
            for name in ('live', 'NTP', 'NDB'):
                self.assertTrue(math.isclose(full[name], lean[name], rel_tol=1e-5, abs_tol=1e-9), (ins, name))

    def test_values(self):
        v = evaluate(self.build().lower(), {'now': 0.004, 'TP': 99.99, 'DB': 0})['budget']
        self.assertEqual(v['live'], 1)                        # 0.014 s since the last pass, across the wrap
        self.assertAlmostEqual(v['NDB'], 0.004, places=9)


if __name__ == '__main__':
    unittest.main()
