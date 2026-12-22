"""lower() keeps a program's meaning: random programs, each lowered with and without inlining and shared names, against
the same declarations with nothing dropped, inlined or renamed and every property inherited. (chrome/check.py compares
each lowered sheet with Chrome, not with the program.)

Values stay small halves and quarters, so var()'s 6 digits lose nothing and the comparison is exact. No division by a
property: a NaN or an infinity a property would have turned into 0 or clamped goes on through inlined text."""
import random
import unittest

from cssgraph import (FLAG, INTEGER, NUMBER, Program, ProgramError, abs_, evaluate, max_, min_, mod, round_, sign,
                      where)
from cssgraph.evaluate import EvaluationError, serialize
from cssgraph.expr import lift
from cssgraph.lower import Registration, Sheet, _check, _rules


def expression(r, pool, depth):
    if depth == 0 or r.random() < .25:
        return r.choice(pool) if r.random() < .85 else lift(r.choice([0, 1, 2, -1, .5, 3]))

    def sub():
        return expression(r, pool, depth - 1)
    return r.choice([lambda: sub() + sub(), lambda: sub() - sub(), lambda: sub() * sub(), lambda: sub() * r.choice([2, -1, .5]),
                     lambda: min_(sub(), sub()), lambda: max_(sub(), sub()), lambda: abs_(sub()), lambda: sign(sub()),
                     lambda: sub() > sub(), lambda: where(sub() > sub(), sub(), sub()), lambda: mod(sub(), 3),
                     lambda: round_(sub(), 1, r.choice(['nearest', 'up', 'down']))])()


def program(r):
    """Four stages of values under no gate, a flag's or both its values', some read before they are declared (prop()),
    overridden under a gate or a media query, or kept: (program, inputs, the exported names)."""
    p = Program()
    on = p.input('on', kind=FLAG)
    pool, flags, exported = [p.input(f'i{k}') for k in range(3)], [on], []
    inputs = {f'i{k}': r.choice([0, 1, -1, .5, 2.5, 3, -7]) for k in range(3)} | {'on': r.choice([0, 1])}
    for s in range(4):
        with p.stage(f's{s}', f'#L{s}'):
            here, ahead, new_flags = list(pool), [], []
            for k in range(r.randint(3, 7)):
                readable = here
                if r.random() < .3:
                    ahead.append(p.prop(f'f{s}_{len(ahead)}', r.choice([NUMBER, INTEGER])))
                    readable = here + ahead[-1:] * 4
                name, e = f'v{s}_{k}', expression(r, readable, 3)
                kind = INTEGER if e.kind != FLAG and r.random() < .2 else None
                keep = r.random() < .1
                if r.random() < .4:
                    g = r.choice(flags)
                    with p.when(g):
                        v = p.let(name, e, kind=kind, keep=keep)
                    if v.op == 'prop' and r.random() < .5:
                        with p.when(g, 0):
                            p.let(name, expression(r, pool, 2), kind=v.value.kind)
                else:
                    v = p.let(name, e, kind=kind, keep=keep)
                    if v.op == 'prop' and r.random() < .1:
                        with p.media('(m)'):
                            p.let(name, expression(r, pool, 2), kind=v.value.kind)
                    if v.op == 'prop' and r.random() < .1:
                        with p.when(r.choice(flags), overrides=True):
                            p.let(name, expression(r, pool, 2), kind=v.value.kind)
                if v.op != 'prop':
                    continue
                here.append(v)
                if v.kind == FLAG:
                    new_flags.append(v)
                if keep or r.random() < .4:
                    exported.append(v)
            for f in ahead:   # (from earlier stages' values: no cycle)
                p.let(f.value.name, expression(r, pool, 2), kind=f.value.kind, keep=True) if r.random() < .3 else \
                    p.let(f.value.name, expression(r, pool, 2) + pool[0], kind=f.value.kind)
            pool, flags = here, flags + new_flags
    p.export(*exported)
    return p, inputs, [v.value.name for v in exported]


class Random(unittest.TestCase):
    def test_every_lowering_computes_the_same(self):
        compared = 0
        for seed in range(150):
            try:
                p, inputs, exported = program(random.Random(seed))
                _check(p.decls)
            except ProgramError:
                continue   # (a value that turned out constant, a cycle)
            plain = Sheet(list(p.stages.values()), [Registration(q, True) for q in p.props.values()], _rules(p.decls),
                          [q for q in p.props.values() if q.is_input])
            for media in ((), ('(m)',)):
                try:
                    want = evaluate(plain, inputs, media)
                except EvaluationError:
                    continue   # (two gates that both apply)
                if any(serialize(v) != v for vals in want.values() for v in vals.values()):
                    continue
                for how in ({}, {'inline': False}, {'share': lambda stage: True}):
                    got = evaluate(p.lower(**how), inputs, media)
                    for stage, vals in want.items():
                        for n in exported:
                            self.assertEqual(got[stage][n], vals[n], (seed, how, media, stage, n))
                            compared += 1
        self.assertGreater(compared, 5000)


if __name__ == '__main__':
    unittest.main()
