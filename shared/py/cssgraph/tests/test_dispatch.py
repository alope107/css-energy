import unittest

from cssgraph.dispatch import Rules, declarations, pool
from cssgraph.ints import add, gt, mul
from cssgraph.seq import Seq


class TestDispatch(unittest.TestCase):
    def test_pool_names(self):
        temps = [('a', None), ('o_x', None), ('b', None)]
        self.assertEqual(pool(temps, {'o_x'}, out='q-{}', temp='qp{}'), {'a': 'qp0', 'o_x': 'q-o_x', 'b': 'qp1'})
        self.assertEqual(pool(temps, {'o_x'}, temp='p{}', count_outputs=True), {'a': 'p0', 'o_x': 'o_x', 'b': 'p2'})

    def test_variants_share_names(self):
        """two specialised programs print with the same pooled names"""
        bodies = []
        for k in (2, 3):
            s = Seq(['n'], ['x'])
            t = s.mat(mul(s.I('x'), k)); s.named('o', add(t, gt(t, 5)))
            s.dce(['o'])
            names = pool(s.temps, {'o'}, temp='t{}')
            bodies.append(declarations(s.temps, lambda role, n: f'var(--{n})', names))
        self.assertEqual(bodies, [['--t0: calc(2 * var(--x));', '--o: calc(var(--t0) + clamp(0, var(--t0) - 5, 1));'],
                                  ['--t0: calc(3 * var(--x));', '--o: calc(var(--t0) + clamp(0, var(--t0) - 5, 1));']])

    def test_rules_merge_and_conditions(self):
        r = Rules(('vh', 'tc'))
        r.add([(1, 7), (1, 8)], 'A')
        r.add([(2, 7)], 'B')
        r.add([(3, 7), (3, 8)], 'A')                  # same body as mode 1: one rule
        r.add([(4, 9)], 'A')
        self.assertEqual(len(r), 2)
        out = r.css('.x', group=lambda ks: min(k[0] for k in ks))
        self.assertEqual(out[0], (1, '@container ((style(--vh: 1) or style(--vh: 3)) and (style(--tc: 7) or style(--tc: 8)))'
                                     ' or (style(--vh: 4) and style(--tc: 9)) { .x { A } }'))
        self.assertEqual(out[1], (2, '@container style(--vh: 2) and style(--tc: 7) { .x { B } }'))

    def test_one_and_three_keys(self):
        self.assertEqual(Rules(('k',)).condition([(1,), (2,)]), '(style(--k: 1) or style(--k: 2))')
        c = Rules(('a', 'b', 'c')).condition([(1, 1, 1), (1, 2, 2)])
        self.assertEqual(c, 'style(--a: 1) and ((style(--b: 1) and style(--c: 1)) or (style(--b: 2) and style(--c: 2)))')

    def test_key_served_twice_refused(self):
        r = Rules(('k',)); r.add([(1,)], 'A')
        with self.assertRaises(ValueError): r.add([(1,)], 'B')


if __name__ == '__main__':
    unittest.main()
