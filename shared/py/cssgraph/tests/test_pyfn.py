import random
import unittest

from cssgraph.expr import lift
from cssgraph import FLAG, INTEGER, NUMBER, Fn, Program, abs_, clamp, equal, flag, lookup, max_, min_, mod, round_, unequal, where
from cssgraph.chrome.check import INPUT_VALUES, random_expr
from cssgraph.program import Prop
from cssgraph.pyfn import compile_fn, function, interpret, python_source


def straight_line(seed: int, kind_of=lambda rng, e: None, integer: bool = False):
    """A random straight-line program: (values [(Prop, Expr)], results, inputs)."""
    rng = random.Random(seed)
    p = Program()
    names = [f'i{k}' for k in range(3)]
    kind = INTEGER if integer else 'number'
    pool = [p.input(n, kind=kind) for n in names]
    env = {n: (rng.randint(-300, 300) if integer else rng.choice(INPUT_VALUES)) for n in names}
    values = []
    with p.stage('s', '#L0'):
        for k in range(rng.randint(4, 9)):
            e = int_expr(rng, pool, 3) if integer else random_expr(rng, pool, 3)
            k_ = INTEGER if integer or (e.kind != FLAG and rng.random() < 0.2) else None
            v = p.let(f'v{k}', e, kind=k_)
            if v.op == 'prop':
                values.append((v.value, e))
                pool.append(v)
    results = [('r', 'number', pool[-1] * 2 + 1)]
    return values, results, env


def int_expr(rng, pool, depth):
    """Integer arithmetic as js-minus-js's compiler writes it."""
    if depth == 0 or rng.random() < 0.25:
        return rng.choice(pool) if rng.random() < 0.8 else rng.choice([0, 1, 2, -3, 64, 8192])
    sub = lambda: lift(int_expr(rng, pool, depth - 1))
    ops = [
        lambda: sub() + sub(), lambda: sub() - sub(), lambda: sub() * rng.choice([2, 64, -1, 8192]),
        lambda: round_(sub() / rng.choice([2, 32, 10, 64, 4096]), mode='down'),
        lambda: mod(sub(), rng.choice([2, 64, 10])), lambda: min_(sub(), sub()), lambda: max_(sub(), sub(), 0),
        lambda: sub() < sub(), lambda: sub() >= sub(), lambda: equal(sub(), sub()), lambda: unequal(sub(), 3),
        lambda: where(equal(sub(), 0), sub(), sub()), lambda: clamp(0, sub(), 1), lambda: abs_(sub()),
    ]
    return rng.choice(ops)()


class Compiled(unittest.TestCase):
    def check(self, values, results, env):
        f = compile_fn(values, results)
        got, want = f(env), interpret(values, results, env)
        self.assertEqual(got, want, python_source(values, results))

    def test_random_number_programs(self):
        for seed in range(300):
            self.check(*straight_line(seed))

    def test_random_integer_programs(self):
        for seed in range(300):
            self.check(*straight_line(seed, integer=True))

    def test_reads_round_to_six_digits(self):
        a, b = Prop('a', INTEGER), Prop('b', INTEGER)
        values = [(a, a.leaf * 0 + Prop('x', INTEGER).leaf * 3)]
        x = values[0][1]
        values = [(a, x), (b, a.leaf + 1)]
        got, _ = interpret(values, [('b', INTEGER, b.leaf)], {'x': 411523})
        self.assertEqual(compile_fn(values, [('b', INTEGER, b.leaf)])({'x': 411523}), (got, {'x': 411523, 'a': 1234569, 'b': 1234571}))
        self.assertEqual(got['b'], 1234570)     # a = 1234569 reads as 1.23457e+06, b = 1234571 too

    def test_integer_store_rounds_halves_up(self):
        a = Prop('a', INTEGER)
        x = Prop('x', 'number').leaf
        values = [(a, x / 4)]
        for v in (2, 6, -2, -6, 0.5):
            self.assertEqual(compile_fn(values)({'x': v})[1]['a'], interpret(values, [], {'x': v})[1]['a'])

    def test_lookup_and_custom_ops(self):
        p = Program()
        with p.stage('s', '#L0'):
            k = p.let('k', p.input('n', kind=INTEGER) + 1, kind=INTEGER, keep=True)
            t = lookup(k, {1: 10, 2: 20}, 5)
        values = [(k.value, p.decls[0].expr)]
        self.check(values, [('t', 'number', t)], {'n': 1})
        double = Fn('double', lambda v: 2 * v)
        with self.assertRaisesRegex(ValueError, 'Python spelling'):
            python_source([], [('d', 'number', double(Prop('y', 'number').leaf))])
        double2 = Fn('double2', lambda v: 2 * v, source=lambda a: f'(2 * {a[0]})')
        y = Prop('y', 'number')
        self.check([], [('d', 'number', double2(y.leaf))], {'y': 4})

    def test_check_mode(self):
        values, results, env = straight_line(7)
        self.assertEqual(compile_fn(values, results, check=True)(env), interpret(values, results, env))



class TestFunction(unittest.TestCase):
    def test_function_of_leaves(self):
        a, b = Prop('a', INTEGER).leaf, Prop('b', INTEGER).leaf
        f = function(mod(a * b + 7, 10) + equal(a, b), (a, b))
        self.assertEqual([f(3, 4), f(5, 5), f(-2, 3)], [9, 3, 1])

if __name__ == '__main__':
    unittest.main()
