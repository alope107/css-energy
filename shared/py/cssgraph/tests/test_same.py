import unittest

from cssgraph.same import Compare


def run(a, b):
    out = []
    t = Compare(points=300).run(a, b, out=out.append)
    return dict(t), out


class TestSame(unittest.TestCase):
    def test_spellings(self):
        a = ('@container style(--k: 1) { .x { --s: calc(var(--a) + var(--b)); --e: calc(1 - min(1, max(var(--a) - 3, 3 - var(--a)))); '
             'color: red; } }')
        b = '@container style(--k: 1) { .x { --s: calc(var(--b) + var(--a)); --e: calc(1 - min(1, abs(var(--a) - 3))); color: red; } }'
        t, out = run(a, b)
        self.assertEqual((t.get('evaluated'), t.get('identical'), t.get('differ')), (2, 1, None))
        self.assertEqual(out, [])

    def test_a_rare_branch_differs(self):
        a = '.x { --v: if(style(--op: 7): calc(var(--a) * (1 - min(1, abs(var(--b) - 12345)))); else: 0); }'
        b = '.x { --v: if(style(--op: 7): var(--a); else: 0); }'
        t, out = run(a, b)
        self.assertEqual(t.get('differ'), 1, out)

    def test_inlined_and_missing(self):
        t, out = run('.x { --t: calc(2 * var(--a)); --v: calc(var(--t) + 1); }', '.x { --v: calc(2 * var(--a) + 1); }')
        self.assertEqual((t.get('inlined'), t.get('differ')), (1, None), out)
        t, out = run('.x { --v: 1; } .y { --w: 2; }', '.x { --v: 1; }')
        self.assertEqual(t.get('only in A'), 1)

    def test_strings_with_escapes(self):
        a = '@counter-style c { system: fixed 32; symbols: " " "\\"" "\'" "{"; } .x { --v: calc(var(--a) + 1); }'
        t, out = run(a, a.replace('var(--a) + 1', '1 + var(--a)'))
        self.assertEqual((t.get('canonical'), t.get('differ')), (1, None), out)


if __name__ == '__main__':
    unittest.main()
