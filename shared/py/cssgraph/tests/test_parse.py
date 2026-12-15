import unittest

from cssgraph import Program
from cssgraph.css import to_css
from cssgraph.parse import ParseError, parse


class Parse(unittest.TestCase):
    def setUp(self):
        self.p = Program()
        self.leaves = {}

    def resolve(self, name, fallback):
        if name not in self.leaves:
            self.leaves[name] = self.p.input(name)
        return self.leaves[name] if fallback is None else self.leaves[name] + fallback  # (a test stand-in)

    def round_trip(self, text):
        return to_css(parse(text, self.resolve))

    def test_round_trip(self):
        for text in ['var(--a) - 2 * var(--b)', 'max(0, var(--a) - 0.5)', '1 - var(--a)',
                     'var(--b) * (var(--a) + 1)', 'var(--a) / (var(--b) + var(--c))',
                     'sign(max(0, var(--a) - var(--b)))', 'round(down, var(--a) / 10)', 'mod(var(--a), -2.5)',
                     'clamp(-1, var(--a), 2)', 'hypot(var(--a), var(--b), 3)']:
            self.assertEqual(self.round_trip(text), text)

    def test_legacy_spellings(self):
        self.assertEqual(self.round_trip('calc((-1 * var(--a)) + (var(--b)))'), '-1 * var(--a) + var(--b)')
        self.assertEqual(self.round_trip('0.000000001'), '0.000000001')
        self.assertEqual(self.round_trip('-12.5 - var(--a)'), '-12.5 - var(--a)')
        self.assertEqual(self.round_trip('1e-9 + var(--a)'), 'var(--a) + 0.000000001')
        self.assertEqual(self.round_trip('round(up, var(--a), 0.5)'), 'round(up, var(--a), 0.5)')

    def test_fallback_goes_to_the_resolver(self):
        self.assertEqual(self.round_trip('var(--a, 3)'), 'var(--a) + 3')

    def test_errors(self):
        for bad in ['var(--a) +', 'foo(1)', '- var(--a)', '1 2', 'var(--a']:
            with self.assertRaises(ParseError, msg=bad):
                parse(bad, self.resolve)



class TestIf(unittest.TestCase):
    def test_if_round_trip(self):
        from cssgraph import INTEGER, Prop, cond, style
        from cssgraph.css import to_css
        props = {}
        def resolve(name, fallback):
            if name not in props: props[name] = Prop(name, INTEGER)
            return props[name].leaf
        text = ('if(style(--i: 1) and (style(--j: 2) or style(--j: -3)): calc(var(--c) + 1); not style(--j: 0): '
                'var(--c); else: 7)')
        e = parse(text, resolve)
        i, j, c = (props[n].leaf for n in 'ijc')
        self.assertIs(e, cond([(style(i, 1) & (style(j, 2) | style(j, -3)), c + 1), (~style(j, 0), c)], 7))
        self.assertEqual(to_css(e), text)
        self.assertIs(parse('calc(2 * if(style(--i: 4): 1; else: var(--c)))', resolve), 2 * cond([(style(i, 4), 1)], c))

if __name__ == '__main__':
    unittest.main()
