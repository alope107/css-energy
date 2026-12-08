import gc
import random
import unittest
import weakref

from cssgraph.ints import (K, add, and_, anyeq, eq, fdiv, ge, gt, inrange, isK, ite, kv, le, lt, mod, mul, mx, mn, ne,
                           not_, or_, sub)
from cssgraph.seq import Seq, css, leaf_of


def counter(evaluator='py', skip=True, calls=None):
    """n counts the inputs above 3; big is set when x > 10; a block under a constant-0 guard records its runs in calls"""
    s = Seq(['n', 'big', 'acc'], ['x'], skip=skip, evaluator=evaluator)
    x = s.I('x')
    for _ in s.when(gt(x, 3)):
        s.set('n', add(s.v('n'), 1))
        for _ in s.when(gt(x, 10)): s.set('big', 1)
        s.set('acc', add(s.v('acc'), mul(x, 2)))
    for _ in s.when(and_(gt(x, 3), K(0))):        # (never runs where skip)
        if calls is not None: calls.append(1)
        s.set('acc', 999)
    return s


def run(s, x, n=0, big=0, acc=0):
    return s.run_python({('S', 'n'): n, ('S', 'big'): big, ('S', 'acc'): acc, ('I', 'x'): x})[0]


class TestSeq(unittest.TestCase):
    def test_guarded_sets(self):
        for ev in ('py', 'interp', 'both'):
            s = counter(ev)
            self.assertEqual(run(s, 2, 5, 0, 7), {'n': 5, 'big': 0, 'acc': 7})
            self.assertEqual(run(s, 4, 5, 0, 7), {'n': 6, 'big': 0, 'acc': 15})
            self.assertEqual(run(s, 11, 0, 0, 0), {'n': 1, 'big': 1, 'acc': 22})

    def test_dead_block_skipped(self):
        calls = []
        s = counter(calls=calls)
        self.assertEqual(calls, [])
        ref = counter(skip=False, calls=calls)
        self.assertEqual(calls, [1])
        for x in (0, 4, 12):
            self.assertEqual(run(s, x, 1, 0, 3), run(ref, x, 1, 0, 3))

    def test_temps_hash_consed(self):
        s = Seq(['a'], ['x'])
        t1 = s.mat(add(s.I('x'), 1)); t2 = s.mat(add(1, s.I('x')))
        self.assertIs(t1, t2)
        self.assertEqual(len(s.temps), 1)
        self.assertEqual(leaf_of(t1), ('T', s.temps[0][0]))
        self.assertIs(s.mat(K(3)), K(3))
        self.assertIs(s.mat(s.I('x')), s.I('x'))

    def test_dce_and_inline_keep_values(self):
        rng = random.Random(1)
        for seed in range(20):
            rng.seed(seed)
            s = Seq(['a', 'b'], ['x', 'y'])
            vals = [s.I('x'), s.I('y'), s.v('a')]
            for _ in range(12):
                p, q = rng.choice(vals), rng.choice(vals)
                op = rng.choice([add, sub, lambda u, v: mx(u, v), lambda u, v: mod(u, 7), lambda u, v: fdiv(u, 3),
                                 lambda u, v: ite(lt(u, v), u, v), lambda u, v: eq(u, v)])
                vals.append(s.mat(op(p, q)))
            for _ in s.when(ne(vals[-1], vals[-2])): s.set('a', vals[-3])
            s.set('b', vals[-4])
            env = {('S', 'a'): rng.randint(-50, 50), ('S', 'b'): 0, ('I', 'x'): rng.randint(-50, 50), ('I', 'y'): rng.randint(-50, 50)}
            want = s.run_python(env)[0]; n0 = len(s.temps)
            s.dce(keep=()); n1 = len(s.temps)
            self.assertEqual(s.run_python(env)[0], want)
            s.inline(keep=())
            self.assertEqual(s.run_python(env)[0], want)
            self.assertLessEqual(len(s.temps), n1); self.assertLessEqual(n1, n0)

    def test_named_outputs_kept(self):
        s = Seq(['a'], ['x'])
        s.named('o_x', add(s.I('x'), 5))
        s.mat(mul(s.I('x'), 9))                       # (unused: dropped)
        s.dce(keep=['o_x']); s.inline(keep={'o_x'})
        self.assertEqual([n for n, _ in s.temps], ['o_x'])
        self.assertEqual(s.run_python({('S', 'a'): 0, ('I', 'x'): 2})[1][('T', 'o_x')], 7)

    def test_leaves_die_with_their_program(self):
        """cssgraph keeps results on their first argument: a Seq's leaves must not outlive it"""
        s = counter(); r = weakref.ref(s.I('x').value)
        a, b = Seq(['v']), Seq(['v'])
        self.assertIsNot(a.S('v'), b.S('v'))
        del s; gc.collect()
        self.assertIsNone(r())

    def test_canonical_text(self):
        """programs that build the same product in different orders print it alike"""
        a = Seq([], ['p', 'q']); ap = a.I('p'); aq = a.I('q')      # (leaves made in opposite orders: factor order by
        b = Seq([], ['p', 'q']); bq = b.I('q'); bp = b.I('p')      # node id differs)
        ref = lambda role, n: f'var(--{n})'
        self.assertEqual(css(add(mul(ap, aq), 1), ref), css(add(mul(bq, bp), 1), ref))


class TestInts(unittest.TestCase):
    def ev(self, e, **env):
        s = Seq(['r'], list(env)); s.set('r', e(*[s.I(k) for k in env]))
        return s.run_python({('S', 'r'): 0, **{('I', k): v for k, v in env.items()}})[0]['r']

    def test_division_and_mod(self):
        for a in (-7, -1, 0, 5, 9):
            self.assertEqual(self.ev(lambda x: fdiv(x, 2), x=a), a // 2)
            self.assertEqual(self.ev(lambda x: mod(x, 3), x=a), a % 3)

    def test_comparisons_and_flags(self):
        for a, b in ((1, 2), (2, 2), (3, 2), (-4, 0)):
            for f, want in ((eq, a == b), (ne, a != b), (lt, a < b), (le, a <= b), (gt, a > b), (ge, a >= b)):
                self.assertEqual(self.ev(lambda x, y: f(x, y), x=a, y=b), int(want), (f.__name__, a, b))
            self.assertEqual(self.ev(lambda x, y: and_(gt(x, 0), lt(y, 3)), x=a, y=b), int(a > 0 and b < 3))
            self.assertEqual(self.ev(lambda x, y: or_(gt(x, 2), not_(lt(y, 3))), x=a, y=b), int(a > 2 or not b < 3))
            self.assertEqual(self.ev(lambda x, y: ite(inrange(x, 1, 2), mn(x, y), y), x=a, y=b), min(a, b) if 1 <= a <= 2 else b)
            self.assertEqual(self.ev(lambda x, y: anyeq(x, (2, 3)), x=a, y=b), int(a in (2, 3)))

    def test_constants_fold(self):
        x = Seq([], ['x']).I('x')
        self.assertTrue(isK(and_(gt(x, 0), K(0)), 0))
        self.assertIs(and_(gt(x, 0), K(1)), gt(x, 0))
        self.assertTrue(isK(or_(gt(x, 0), True), 1))
        self.assertEqual(kv(add(2, 3)), 5)
        self.assertTrue(isK(eq(4, 4), 1))


if __name__ == '__main__':
    unittest.main()
