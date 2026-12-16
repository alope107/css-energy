#!/usr/bin/env python3
"""check.py [PROGRAMS=200] [SEED=1]: the Python backend against Chrome (`make cssgraph-check`, a few seconds).

Builds random programs: every math function, gates on flags from earlier stages, alternatives under complementary
gates, <integer> properties, input values from tiny to past 2^20. Each program is lowered twice, inlined and fully
materialised, and evaluated in Python. The sheets go into one page, and headless Chromium computes the same values.
Every registered property on every element is compared, at the 6 significant digits Chrome serializes. Tree lookups
(@function levels: expr.tree with numbers, css.fn_tree with <custom-ident> leaves) are checked at random indices too.
Exits 1 if anything differs.

Run from the repo root (shared/py on the path): python3 shared/py/cssgraph/chrome/check.py. Playwright resolves from
css-physics/node_modules; in a worktree without one, NODE_PATH=<main checkout>/css-physics/node_modules.
"""
from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from cssgraph import (ANY, FLAG, INTEGER, Program, abs_, clamp, cos, evaluate, hypot, max_, min_,  # noqa: E402
                      mod, pow_, rem, round_, sign, sin, sqrt, stylesheet, tree, var_or, where)
from cssgraph.css import fn_tree, number, tree_radices  # noqa: E402
from cssgraph.expr import lift  # noqa: E402
from cssgraph.evaluate import compute, serialize  # noqa: E402
from cssgraph.parse import parse  # noqa: E402

STAGES = 4
INPUTS = 3
INPUT_VALUES = [0, 1, -1, 0.5, 2.5, 3, -7.25, 0.1, 0.0000123, 123456.789, 1048575, 99.99]
CONSTANTS = [0, 1, 2, -1, 0.5, 3, 0.001, 100, -2.5]


def random_expr(rng: random.Random, pool: list, depth: int):
    if depth == 0 or rng.random() < 0.25:
        return rng.choice(pool) if rng.random() < 0.8 else lift(rng.choice(CONSTANTS))

    def sub():
        return random_expr(rng, pool, depth - 1)

    def divide(a, b):
        return a if b.is_const and b.value == 0 else a / b  # a constant 0 divisor is a build error

    ops = [
        lambda: sub() + sub(),
        lambda: sub() - sub(),
        lambda: sub() * sub(),
        lambda: sub() * rng.choice(CONSTANTS[1:]) / rng.choice([3, 7, 0.25]),
        lambda: sub() / (abs_(sub()) + 1),
        lambda: divide(sub(), sub()),
        lambda: min_(sub(), sub()),
        lambda: max_(sub(), sub(), rng.choice(CONSTANTS)),
        lambda: clamp(-1, sub(), 2),
        lambda: abs_(sub()),
        lambda: sign(sub()),
        lambda: mod(sub(), rng.choice([3, -2.5, 0.7])),
        lambda: rem(sub(), rng.choice([3, -2.5])),
        lambda: round_(sub(), rng.choice([1, 0.5, 10]), rng.choice(['nearest', 'up', 'down', 'to-zero'])),
        lambda: hypot(sub(), sub()),
        lambda: sqrt(abs_(sub())),
        lambda: pow_(sub(), 2),
        lambda: sin(sub()) + cos(sub()),
        lambda: sub() > sub(),
        lambda: where(sub() > sub(), sub(), sub()),
    ]
    return rng.choice(ops)()


def build(seed: int, tag: str) -> tuple[Program, dict[str, float]]:
    """A random program; the same seed gives the same program under another tag (names are prefixed with it)."""
    rng = random.Random(seed)
    p = Program()
    names = [f'{tag}i{k}' for k in range(INPUTS)]
    pool = [p.input(n) for n in names]
    inputs = {n: rng.choice(INPUT_VALUES) for n in names}
    flags: list[tuple[object, int]] = []
    values = []
    for s in range(STAGES):
        with p.stage(f'{tag}s{s}', f'#{tag}L{s}'):
            for k in range(rng.randint(3, 6)):
                name = f'{tag}v{s}_{k}'
                expr = random_expr(rng, pool, 3)
                kind = INTEGER if expr.kind != FLAG and rng.random() < 0.2 else None
                earlier = [f for f, fs in flags if fs < s]
                if earlier and rng.random() < 0.4:
                    gate = rng.choice(earlier)
                    with p.when(gate):
                        v = p.let(name, expr, kind=kind)
                    if v.op == 'prop' and rng.random() < 0.5:
                        with p.when(gate, 0):
                            p.let(name, random_expr(rng, pool, 2), kind=v.value.kind)
                else:
                    v = p.let(name, expr, kind=kind)
                if v.op != 'prop':
                    continue  # a constant: nothing declared
                values.append(v)
                pool.append(v)
                if v.kind == FLAG:
                    flags.append((v, s))
    p.export(*rng.sample(values, len(values) // 2), *values[-2:])
    return p, inputs


def fixed(tag: str, a: float = 3) -> tuple[Program, dict[str, float]]:
    """Cases random programs don't reach: gates on integers outside 0-255, '*' properties and var() fallbacks
    (rigid3d's running totals: J = K + d under a gate, K = J on the next element, JP left as tokens), an overriding
    gate."""
    p = Program()
    a_ = p.input(f'{tag}a')
    with p.stage(f'{tag}s0', f'#{tag}L0'):
        big = p.let(f'{tag}big', a_ * 100, kind=INTEGER)
        neg = p.let(f'{tag}neg', -a_, kind=INTEGER)
        on = p.let(f'{tag}on', a_ > 2)
        positive = p.let(f'{tag}pos', a_ > 0)
    K = p.prop(f'{tag}K', ANY)
    with p.stage(f'{tag}s1', f'#{tag}L1'):
        with p.when(big, 300):
            hit_big = p.let(f'{tag}hitbig', a_ + 0.5)
        with p.when(neg, -3):
            hit_neg = p.let(f'{tag}hitneg', a_ + 0.25)
        with p.when(on):
            j = p.let(f'{tag}J', var_or(K, a_) + 1 / 3)
    with p.stage(f'{tag}s2', f'#{tag}L2'), p.when(on):
        p.let(f'{tag}K', j, kind=ANY)
    with p.stage(f'{tag}s3', f'#{tag}L3'):
        tokens = p.let(f'{tag}JP', var_or(K, -1) * 7 + 1 / 7, kind=ANY)
        plain = p.let(f'{tag}plain', K + 2)   # invalid where K has no value: then as if undeclared (0)
    with p.stage(f'{tag}s4', f'#{tag}L4'):
        read = p.let(f'{tag}read', var_or(tokens, 11) * 3)
        with p.when(on, overrides=True):   # declared first; its rule goes after pos's, and wins where both apply
            over = p.let(f'{tag}over', a_ * 5)
        with p.when(positive):
            p.let(f'{tag}over', a_ * 2)
    p.export(hit_big, hit_neg, read, plain, over)
    return p, {f'{tag}a': a}
def tree_program(seed: int, tag: str) -> tuple[Program, dict[str, float]]:
    """A tree lookup (expr.tree: @function levels) over a random sparse table, 1-4 digits, at a random index (in range
    or past it)."""
    rng = random.Random(seed)
    n, levels = rng.choice([5, 40, 300, 700]), rng.randint(1, 4)
    radices = tree_radices(n, levels)
    table = {k: rng.choice(CONSTANTS + [k, -k * 0.5]) for k in range(n) if rng.random() < 0.7}
    k = rng.randrange(n + 3)
    inputs, digits = {}, []
    p = Program()
    with p.stage(f'{tag}s0', f'#{tag}L0'):
        for i, r in enumerate(radices):
            span = math.prod(radices[i + 1:])
            inputs[f'{tag}i{i}'] = (k // span) % r if i else k // span
            digits.append((p.let(f'{tag}d{i}', p.input(f'{tag}i{i}', kind=INTEGER) + 0, kind=INTEGER, keep=True), r))
        p.export(p.let(f'{tag}x', tree(digits, table, rng.choice([0, -1, 2.5]), name=f'{tag}t')))
    return p, inputs


def ident_trees(count: int, seed: int) -> tuple[str, str, dict[str, str]]:
    """css.fn_tree with <custom-ident> leaves (js-minus-js's read ports pick an anchor name this way): (css, html,
    {element id: the expected name}), read back through a registered <custom-ident>."""
    rng = random.Random(seed)
    css, html, want = ['@property --tid{syntax:"<custom-ident>";inherits:false;initial-value:--none}'], [], {}
    for t in range(count):
        n, levels = rng.choice([7, 64, 512, 3000]), rng.randint(1, 3)
        radices = tree_radices(n, levels)
        names = [f'nt{t}d{i}' for i in range(levels)]
        css += [f'@property --{d}{{syntax:"<integer>";inherits:true;initial-value:0}}' for d in names]
        leaves = {k: f'--leaf{k}' for k in range(n) if rng.random() < 0.8}
        rules, call = fn_tree(f'nt{t}', list(zip(names, radices)), leaves.get, '--dflt')
        css += rules + [f'.nt{t}{{--tid:{call}}}']
        for j in range(4):
            k = rng.randrange(n + 2)
            ds = [(k // math.prod(radices[i + 1:])) % r if i else k // math.prod(radices[i + 1:]) for i, r in enumerate(radices)]
            el = f'nt{t}e{j}'
            html.append(f'<div style="{";".join(f"--{d}:{v}" for d, v in zip(names, ds))}"><div id="{el}" class="nt{t}"></div></div>')
            want[el] = leaves.get(k, '--dflt')
    return '\n'.join(css), '\n'.join(html), want


def page(programs: list[tuple[str, object, dict[str, float]]], extra: tuple[str, str] = ('', '')) -> str:
    css, html = [], []
    for tag, sheet, inputs in programs:
        css.append(stylesheet(sheet, 'shared/py/cssgraph/chrome/check.py'))
        css.append(f'#{tag}R{{{";".join(f"--{n}:{number(v)}" for n, v in inputs.items())}}}')
        nest = ''.join(f'<div id="{s.selector[1:]}">' for s in sheet.stages)
        html.append(f'<div id="{tag}R">{nest}{"</div>" * len(sheet.stages)}</div>')
    return ('<!doctype html><meta charset="utf-8"><title>cssgraph check</title>\n<style>\n' + '\n'.join(css) + extra[0]
            + '</style>\n' + '\n'.join(html) + extra[1] + '\n')


def chrome_values(html: str, want: dict[str, list[str]]) -> dict[str, dict[str, str]]:
    with tempfile.TemporaryDirectory() as d:
        page_path, want_path = os.path.join(d, 'check.html'), os.path.join(d, 'want.json')
        with open(page_path, 'w') as f:
            f.write(html)
        with open(want_path, 'w') as f:
            json.dump(want, f)
        out = subprocess.run(['node', os.path.join(HERE, 'read_values.js'), page_path, want_path],
                             capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def sheets(n_programs: int, seed: int) -> list[tuple[str, object, dict[str, float]]]:
    """(tag, sheet, inputs): each random program inlined (tag a…) and fully materialised (m…), then the fixed
    ones."""
    out = []
    for i in range(n_programs):
        for tag, inline in ((f'a{i}x', True), (f'm{i}x', False)):
            prog, inputs = build(seed * 100003 + i, tag)
            out.append((tag, prog.lower(inline=inline), inputs))
    for tag, a in (('fx', 3), ('fy', 1)):   # (fy: the gates off, K never declared)
        prog, inputs = fixed(tag, a)
        out.append((tag, prog.lower(), inputs))
    for i in range(max(4, n_programs // 10)):
        prog, inputs = tree_program(seed * 7919 + i, f't{i}x')
        out.append((f't{i}x', prog.lower(), inputs))
    return out


def _tokens_value(text: str) -> float:
    """The value of a '*' property's tokens (numbers only: its var()s were substituted where it was declared).
    Parsing folds the constants, to 12 significant digits (expr._clean), so compare it to 10."""
    def no_vars(name, fallback):
        raise ValueError(f'unsubstituted var(--{name}) in {text!r}')
    return compute(parse(text, no_vars), lambda prop: None)


def main(n_programs: int = 200, seed: int = 1) -> int:
    programs = sheets(n_programs, seed)
    expected = {}  # element id -> {property: value}
    for _, sheet, inputs in programs:
        element = {s.name: s.selector[1:] for s in sheet.stages}
        for stage, vals in evaluate(sheet, inputs).items():
            expected[element[stage]] = vals
    icss, ihtml, iwant = ident_trees(max(4, n_programs // 20), seed)
    want = {el: list(v) for el, v in expected.items()} | {el: ['tid'] for el in iwant}
    got = chrome_values(page(programs, ('\n' + icss, '\n' + ihtml)), want)
    bad = []
    tokens = {p.name for _, sheet, _ in programs for r in sheet.registrations for p in (r.prop,) if p.kind == ANY}
    for el, vals in expected.items():
        for name, v in vals.items():
            have = got[el][name]
            if name in tokens:   # a '*' property: Chrome gives its tokens ('' where it has none)
                if v is None or have == '':
                    same = v is None and have == ''
                else:
                    same = math.isclose(_tokens_value(have), v, rel_tol=1e-10)
                if not same:
                    bad.append(f'{el} --{name}: python {v!r}, chrome tokens {have!r}')
                continue
            want = serialize(v)
            if have == '' or float(have) != want:
                bad.append(f'{el} --{name}: python {want!r} ({v!r}), chrome {have!r}')
    for el, name in iwant.items():
        if got[el]['tid'] != name:
            bad.append(f'{el} --tid (fn_tree): python {name}, chrome {got[el]["tid"]!r}')
    total = sum(len(v) for v in expected.values()) + len(iwant)
    print(f'{len(programs)} sheets, {total} values compared, {len(bad)} differ')
    for line in bad[:40]:
        print('  ' + line)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(*(int(a) for a in sys.argv[1:])))
