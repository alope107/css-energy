import unittest

from cssgraph import INTEGER, Program, ProgramError


def names(sheet):
    return [p.name for r in sheet.rules for p, _ in r.decls]


class Checks(unittest.TestCase):
    def test_gate_from_the_same_stage(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            f = p.let('f', a > 0)
        with p.stage('s'), p.when(f):
            p.export(p.let('x', a))
        with self.assertRaisesRegex(ProgramError, 'gate reads the parent'):
            p.lower()

    def test_read_before_declared(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            pass
        with p.stage('two', '#L1'):
            y = p.let('y', a + 1)
        with p.stage('one'):
            p.export(p.let('x', y * 2))
        with self.assertRaisesRegex(ProgramError, 'before any stage declares it'):
            p.lower()

    def test_cycle(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            f = p.let('f', a > 0)
        with p.stage('two', '#L1'):
            with p.when(f):
                u = p.let('u', a)
            with p.when(f, 0):
                p.let('u', u + 1)  # --u: calc(var(--u) + 1) reads itself
        p.export(u)
        with self.assertRaisesRegex(ProgramError, 'cycle in stage .two.: --u -> --u'):
            p.lower()

    def test_gate_named_before_it_is_declared(self):
        p = Program()
        a = p.input('a')
        f = p.prop('f', 'flag')
        with p.stage('two', '#L1'), p.when(f):
            x = p.let('x', a * 2)
        with p.stage('one', '#L0'):
            pass
        p.export(x)
        with self.assertRaisesRegex(ProgramError, 'no earlier stage declares'):
            p.lower()   # never declared
        with p.stage('one'):
            p.let('f', a > 0)
        with self.assertRaisesRegex(ProgramError, 'no earlier stage declares'):
            p.lower()   # declared, but on a later stage than the one it gates (stage order is first use)

    def test_when_any_declares_under_each_gate(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('one', '#L0'):
            f, g = p.let('f', a > 0), p.let('g', b > 0)
        with p.stage('two', '#L1'), p.when_any(f, g):
            x = p.let('x', a + b)
        p.export(x)
        rules = [r for r in p.lower().rules if r.stage.name == 'two']
        self.assertEqual([r.gate.prop.name for r in rules], ['f', 'g'])
        self.assertIs(rules[0].decls[0][1], rules[1].decls[0][1])

    def test_duplicate_in_one_gate(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.let('x', a)
            with self.assertRaisesRegex(ProgramError, 'declared twice'):
                p.let('x', a + 1)

    def test_errors_at_build_time(self):
        p = Program()
        a = p.input('a')
        with self.assertRaisesRegex(ProgramError, 'outside a stage'):
            p.let('x', a)
        with p.stage('s', '#L0'):
            with self.assertRaisesRegex(ProgramError, 'takes a property'):
                with p.when(a > 0):
                    pass
            with self.assertRaisesRegex(ProgramError, 'is a number'):
                with p.when(a):
                    pass


class Liveness(unittest.TestCase):
    def test_unused_values_are_dropped(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            p.let('unused', a * a)
            x = p.let('x', a * 3, keep=True)
            p.let('y', x + a)
        self.assertEqual(names(p.lower()), ['x'])

    def test_constants_are_not_declared(self):
        p = Program()
        with p.stage('s', '#L0'):
            self.assertEqual(p.let('k', 3).value, 3)


class Inlining(unittest.TestCase):
    def test_single_use_in_the_same_rule(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('s', '#L0'):
            t = p.let('t', a * b + 1)
            x = p.let('x', t * a)
        p.export(x)
        sheet = p.lower()
        self.assertEqual(names(sheet), ['x'])
        self.assertEqual(names(p.lower(inline=False)), ['t', 'x'])

    def test_not_across_gates(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('one', '#L0'):
            f = p.let('f', a > 0)
        with p.stage('two', '#L1'):
            t = p.let('t', a * b + 1)
            with p.when(f):
                x = p.let('x', t * a)
        p.export(x)
        self.assertEqual(names(p.lower()), ['f', 't', 'x'])

    def test_not_into_a_rounding_property(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            i = p.let('i', a * 2, kind=INTEGER)
            x = p.let('x', i + a)
        p.export(x)
        self.assertEqual(names(p.lower()), ['i', 'x'])

    def test_used_twice_stays(self):
        p = Program()
        a, b = p.input('a'), p.input('b')
        with p.stage('s', '#L0'):
            t = p.let('t', a * b + 1)
            x = p.let('x', t * t)
        p.export(x)
        self.assertEqual(names(p.lower()), ['t', 'x'])

    def test_alias_inlines_however_often_it_is_used(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            t = p.let('t', -a)
            x = p.let('x', t * t)
        p.export(x)
        self.assertEqual(names(p.lower()), ['x'])

    def test_depth_limit(self):
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            v = a
            for k in range(5):
                v = p.let(f'v{k}', v * a + k)
        p.export(v)
        # v0 and v1 inline into v2, which then stays a property, v3 inlines into v4
        self.assertEqual(names(p.lower()), ['v2', 'v4'])


class Inheritance(unittest.TestCase):
    def test_only_what_later_stages_need(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            local = p.let('local', a * a)
            shared = p.let('shared', a * 2, keep=True)
            f = p.let('f', a > 0)
            p.let('x', local * local, keep=True)
        with p.stage('two', '#L1'), p.when(f):
            p.let('y', shared + 1, keep=True)
        with p.stage('three', '#L2'), p.when(f):
            p.let('z', a + 1, keep=True)
        sheet = p.lower()
        self.assertFalse(sheet.registration('local').inherits)
        self.assertTrue(sheet.registration('shared').inherits)
        self.assertTrue(sheet.registration('f').inherits)  # #L2's query reads #L1, below f's stage
        self.assertTrue(sheet.registration('a').inherits)


if __name__ == '__main__':
    unittest.main()
