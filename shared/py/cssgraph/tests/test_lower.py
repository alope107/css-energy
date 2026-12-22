import unittest

from cssgraph import INTEGER, Program, ProgramError, evaluate
from cssgraph.lower import reads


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

    def test_no_cycle_across_gates(self):
        # (a box pair's contact point: ra from rb under one face's flag, rb from ra under the other's)
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            f, g = p.let('f', a > 0), p.let('g', a < 0)
        with p.stage('two', '#L1'):
            ra, rb = p.prop('ra'), p.prop('rb')
            with p.when(f):
                p.let('ra', a), p.let('rb', ra + 1)
            with p.when(g):
                p.let('rb', a), p.let('ra', rb + 1)
        p.export(ra, rb)
        p.lower()

    def test_cycle_through_an_ungated_declaration(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            f = p.let('f', a > 0)
        with p.stage('two', '#L1'):
            x = p.prop('x')
            y = p.let('y', x * 2)
            with p.when(f):
                p.let('x', y + 1)
        p.export(x, y)
        with self.assertRaisesRegex(ProgramError, 'cycle in stage .two.'):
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

    def test_not_a_value_read_before_its_declaration(self):
        """prop() reads b before let() declares it: b's text can't go into a reader already written, so b stays."""
        p = Program()
        x = p.input('x')
        b = p.prop('b')
        with p.stage('s', '#s'):
            a = p.let('a', b + 1)
            p.let('b', x * 2)
        p.export(a)
        self.assertEqual(evaluate(p.lower(), {'x': 3})['s']['a'], 7)   # (1 before: --b was read and nowhere declared)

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

    def test_let_fixes_it(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            carried = p.let('carried', a * 2, keep=True, inherits=False)
            p.let('forced', a * 3, keep=True, inherits=True)
            out = p.let('out', a * 4, inherits=False)
            p.export(out)
        with p.stage('two', '#L1'):
            p.let('y', carried + 1, keep=True)
        sheet = p.lower(share=lambda st: True)
        self.assertFalse(sheet.registration('carried').inherits)   # read by a later stage
        self.assertTrue(sheet.registration('forced').inherits)     # read by nothing later
        self.assertFalse(sheet.registration('out').inherits)       # exported
        self.assertIn('forced', names(sheet))                      # never given a shared name

    def test_one_choice_per_property(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            p.let('x', a, inherits=False)
        with self.assertRaisesRegex(ProgramError, 'inherits=False, and again with inherits=True'):
            with p.stage('two', '#L1'):
                p.let('x', a + 1, inherits=True)


class Media(unittest.TestCase):
    def test_a_media_query_overrides_where_it_matches(self):
        from cssgraph import evaluate
        from cssgraph.css import rule
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            x = p.let('x', 0, keep=True)
            with p.media('(pointer: coarse)'):
                p.let('x', a * 2)
        p.export(x)
        sheet = p.lower()
        self.assertEqual([r.media for r in sheet.rules], [None, '(pointer: coarse)'])   # (after the others)
        self.assertEqual(rule(sheet.rules[1]), '@media (pointer: coarse){#L0{--x:calc(2 * var(--a))}}')
        self.assertEqual(evaluate(sheet, {'a': 3})['s']['x'], 0)
        self.assertEqual(evaluate(sheet, {'a': 3}, media={'(pointer: coarse)'})['s']['x'], 6)

    def test_not_an_unconditional_declaration_after_one(self):
        p = Program()
        with p.stage('s', '#L0'):
            with p.media('(pointer: coarse)'):
                p.let('x', p.input('a') * 2)
            with self.assertRaisesRegex(ProgramError, 'declared twice'):
                p.let('x', 1, keep=True)


class Lookup(unittest.TestCase):
    def test_a_table_by_an_integer_property(self):
        from cssgraph import evaluate, lookup
        from cssgraph.css import rule
        p = Program()
        a = p.input('a')
        with p.stage('s', '#L0'):
            j = p.let('j', a + 0, kind=INTEGER, keep=True)
            p.export(p.let('x', lookup(j, {1: 10, 2: 20.5}) * 2))
        sheet = p.lower()
        self.assertIn('--x:calc(2 * if(style(--j: 1): 10; style(--j: 2): 20.5; else: 0))', rule(sheet.rules[0]))
        self.assertEqual(evaluate(sheet, {'a': 2})['s']['x'], 41)
        self.assertEqual(evaluate(sheet, {'a': 3})['s']['x'], 0)

    def test_select_branches_are_expressions(self):
        from cssgraph import evaluate, select
        from cssgraph.css import rule
        from cssgraph.pyfn import function
        p = Program()
        a, b = p.input('a', kind=INTEGER), p.input('b', kind=INTEGER)
        with p.stage('s', '#L0'):
            j = p.let('j', a + 0, kind=INTEGER, keep=True)
            x = select(j, {1: b + 1, 2: b, 3: b * b}, 7)
            p.export(p.let('x', 2 * x, kind=INTEGER))
        sheet = p.lower()
        self.assertIn('--x:calc(2 * if(style(--j: 1): calc(var(--b) + 1); style(--j: 2): var(--b); '
                      'style(--j: 3): calc(var(--b) * var(--b)); else: 7))', rule(sheet.rules[0]))
        for av, want in ((1, 12), (2, 10), (3, 50), (4, 14)):
            self.assertEqual(evaluate(sheet, {'a': av, 'b': 5})['s']['x'], want)
        f = function(x, (j, b))
        self.assertEqual([f(1, 5), f(2, 5), f(3, 5), f(9, 5)], [6, 5, 25, 7])
        self.assertIs(select(j, {1: b, 2: b}, b), b)                       # equal branches fold

    def test_cond_compound_queries(self):
        from cssgraph import cond, evaluate, style
        from cssgraph.css import rule
        from cssgraph.pyfn import function
        p = Program()
        a, b, c = p.input('a', kind=INTEGER), p.input('b', kind=INTEGER), p.input('c', kind=INTEGER)
        with p.stage('s', '#L0'):
            i = p.let('i', a + 0, kind=INTEGER, keep=True)
            j = p.let('j', b + 0, kind=INTEGER, keep=True)
            x = cond([(style(i, 1) & (style(j, 2) | style(j, 3)), c + 1), (~style(j, 0), c * 2)], 7)
            p.export(p.let('x', x, kind=INTEGER))
        sheet = p.lower()
        self.assertIn('--x:if(style(--i: 1) and (style(--j: 2) or style(--j: 3)): calc(var(--c) + 1); '
                      'not style(--j: 0): calc(2 * var(--c)); else: 7)', rule(sheet.rules[0]))
        f = function(x, (i, j, c))
        for av, bv, want in ((1, 2, 6), (1, 3, 6), (1, 4, 10), (2, 2, 10), (5, 0, 7), (1, 0, 7)):
            self.assertEqual(evaluate(sheet, {'a': av, 'b': bv, 'c': 5})['s']['x'], want)
            self.assertEqual(f(av, bv, 5), want)
        self.assertIs(cond([(style(i, 1) & style(2, 3), c)], b), b)       # a constant decides a query
        self.assertIs(cond([(style(2, 2), c), (style(i, 1), b)], 0), c)


class SharedNames(unittest.TestCase):
    def test_stage_local_values_share_names(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            f = p.let('f', a > 0)
        with p.stage('two', '#L1'):
            u = p.let('u', a * a, keep=True)
            p.let('k', a > 1, keep=True)
            p.export(p.let('out1', u + 1))
        with p.stage('three', '#L2'), p.when(f):
            v = p.let('v', a * 3, keep=True)
            w = p.let('w', a * 5, keep=True)
            p.export(p.let('out2', v + w))
        sheet = p.lower(share=lambda st: st.name != 'one')
        self.assertEqual(names(sheet), ['f', 'zn0', 'zi0', 'out1', 'zn0', 'zn1', 'out2'])
        self.assertEqual(sorted(r.prop.name for r in sheet.registrations if r.prop.name.startswith('z')),
                         ['zi0', 'zn0', 'zn1'])
        self.assertFalse(sheet.registration('zn0').inherits)
        (out2,) = [e for r in sheet.rules for q, e in r.decls if q.name == 'out2']
        self.assertEqual(sorted(q.name for q in reads(out2)), ['zn0', 'zn1'])

    def test_not_what_another_stage_reads(self):
        p = Program()
        a = p.input('a')
        with p.stage('one', '#L0'):
            u = p.let('u', a * a, keep=True)
        with p.stage('two', '#L1'):
            p.export(p.let('x', u + 1))
        sheet = p.lower(share=lambda st: True)
        self.assertEqual(names(sheet), ['u', 'x'])


if __name__ == '__main__':
    unittest.main()
