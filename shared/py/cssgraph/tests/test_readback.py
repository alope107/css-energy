import unittest

from cssgraph.readback import Readback, declarations, keyframes, offset, reader_count, spread


def rb(k, inherited=True, start=None):
    return Readback(f'q{k}', f'--t{k}', prop=f'X{k}', start=start, inherited=inherited)


class TestReadback(unittest.TestCase):
    def test_reader_count(self):
        self.assertEqual([reader_count(n) for n in (0, 30, 105, 216, 424)], [1, 1, 2, 3, 6])

    def test_spread_in_order_balanced_local_last(self):
        rbs = [rb(k) for k in range(7)] + [rb(9, inherited=False)]
        groups = spread(rbs, 3)
        self.assertEqual([[r.animation for r in g] for g in groups], [['q0', 'q1'], ['q2', 'q3'], ['q4', 'q5', 'q6', 'q9']])
        self.assertEqual(spread(rbs, 1), [rbs])

    def test_declarations_order_and_start(self):
        d = declarations([rb(1, start='var(--i1)'), rb(2)])
        self.assertEqual(d, 'animation-name:q1,q2;animation-duration:auto;animation-iteration-count:1;'
                            'animation-timing-function:linear;animation-fill-mode:both;animation-timeline:--t1,--t2;--X1:var(--i1);')
        self.assertEqual(declarations([]), '')

    def test_keyframes(self):
        self.assertEqual(keyframes('q3', 'X3', '-420', '420'), '@keyframes q3{from{--X3:-420}to{--X3:420}}')

    def test_offset_maps_ends(self):
        """lo at size px, hi at -1 px, linear between: the keyframes' progress (size - top) / (size + 1)"""
        import re
        text = offset('var(--n)', -420, 420, 1000000)
        a, k = map(float, re.match(r'calc\(\((\S+) - var\(--n\) \* (\S+)\) \* 1px\)', text).groups())
        for v, top in ((-420, 1000000), (420, -1), (0, 499999.5)):
            self.assertAlmostEqual(a - v * k, top, places=6)
