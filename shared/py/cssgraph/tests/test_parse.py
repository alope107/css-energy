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


if __name__ == '__main__':
    unittest.main()
