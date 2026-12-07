#!/usr/bin/env python3
"""same-meaning.py A B: do two same-output.sh runs compute the same thing, even where the text differs?

same-output.sh's byte check fails as soon as a refactor spells an expression differently (term order, parentheses,
`sign(Q)` for `sign(max(0, Q))` where Q >= 0). This compares each output's stylesheets rule by rule instead
(a rule is identified by its at-rule conditions, selector and occurrence), and each custom property's value:

  identical   the same text
  canonical   the same expression once parsed and normalised (sums, products and min/max in a fixed order)
  evaluated   different expressions with the same value at 24 random points (every var() an independent input;
              a relative difference below 1e-9 counts as equal, since a different spelling rounds differently),
              and in floats too (Firefox's calc()), within 1e-3 of the larger of the values and 1: a spelling that
              cancels there (k * (1 - x) as k - k * x beside a small value) differs
  differ      none of these: printed with an example point

A declaration only one side has, read only within its own rule there, and neither declared nor read on the other
side, was inlined by the other: it counts as `inlined` and is substituted where its rule reads it before comparing
(the lowering's inliner decides by the expression, so a respelling can change what it inlines). Shared names (--zn…,
numbered in declaration order) shift when that happens: a change to the lowering itself needs a comparison in Chromium
instead.

Rules or declarations on one side only, a changed rule order (except among @property rules, whose order means
nothing) and any other output field that differs are reported too. Exit 1 if anything differs.
Run from the repo root: python3 css-physics/tools/same-meaning.py A B
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
from cssgraph import Fn, Program  # noqa: E402
from cssgraph.evaluate import compute  # noqa: E402
from cssgraph.parse import ParseError, parse  # noqa: E402

POINTS = 24
CSS_FIELDS = ('css', 'shared_css')

# var(--x, fb) for comparing: its value has to depend on both, so a changed fallback shows
_FALLBACK = Fn('var-fallback', lambda x, fb: x + 0.000123 * fb)


def rules(css: str) -> list[tuple[tuple[str, ...], dict[str, str]]]:
    """[(key, {property: value})]: key is the enclosing at-rule preludes and the selector, plus an occurrence
    number when the same key repeats."""
    out, stack, i, seen = [], [], 0, Counter()
    while i < len(css):
        if css.startswith('/*', i):
            i = css.index('*/', i) + 2
            continue
        j = _next_brace(css, i)
        if j < 0:
            break
        if css[j] == '}':
            stack.pop()
            i = j + 1
            continue
        head = re.sub(r'/\*.*?\*/', '', css[i:j], flags=re.S).strip()   # (a label may precede the rule)
        if head.startswith('@') and not head.startswith(('@property', '@keyframes', '@font-face')):
            stack.append(head)  # a conditional group rule: its contents are rules
            i = j + 1
            continue
        end = _matching(css, j)
        key = tuple(stack) + (head,)
        seen[key] += 1
        out.append((key + (f'#{seen[key]}',) if seen[key] > 1 else key, _declarations(css[j + 1:end])))
        i = end + 1
    return out


def _next_brace(s: str, i: int) -> int:
    while i < len(s):
        if s.startswith('/*', i):
            i = s.index('*/', i) + 2
        elif s[i] in '{}':
            return i
        else:
            i += 1
    return -1


def _matching(s: str, j: int) -> int:
    depth = 0
    for k in range(j, len(s)):
        depth += {'{': 1, '}': -1}.get(s[k], 0)
        if depth == 0:
            return k
    raise ValueError(f'unbalanced braces after {s[j - 40:j]!r}')


def _declarations(body: str) -> dict[str, str]:
    out, depth, start = {}, 0, 0
    parts = []
    for k, c in enumerate(body + ';'):
        depth += {'(': 1, ')': -1, '{': 1, '}': -1}.get(c, 0)
        if c == ';' and depth == 0:
            parts.append(body[start:k])
            start = k + 1
    for part in parts:
        if ':' in part:
            name, value = part.split(':', 1)
            out[name.strip()] = value.strip()
    return out


class Comparer:
    def __init__(self):
        self.program = Program()
        self.leaves = {}
        self.rng = random.Random(1)

    def leaf(self, name, fallback):
        if name not in self.leaves:
            self.leaves[name] = self.program.input(name)
        return self.leaves[name] if fallback is None else _FALLBACK(self.leaves[name], fallback)

    def reader(self, inlined: dict[str, str]):
        """A resolver for parse(): var(--x) is an input, or, if x was inlined on the other side, its expression."""
        memo = {}

        def resolve(name, fallback):   # (name without its leading --)
            if f'--{name}' in inlined and fallback is None:
                if name not in memo:
                    memo[name] = parse(inlined[f'--{name}'], resolve)
                return memo[name]
            return self.leaf(name, fallback)
        return resolve

    def verdict(self, a: str, b: str, inlined_a=None, inlined_b=None) -> tuple[str, str]:
        if a == b and not (inlined_a or inlined_b):
            return 'identical', ''
        try:
            ea, eb = parse(a, self.reader(inlined_a or {})), parse(b, self.reader(inlined_b or {}))
        except (ParseError, ZeroDivisionError):
            return 'differ', 'not an expression, and the text differs'
        if canonical(ea) == canonical(eb):
            return ('identical' if a == b else 'canonical'), ''
        names = sorted({n.value.name for e in (ea, eb) for n in e.walk() if n.op == 'prop'})
        for _ in range(POINTS):
            point = {n: self.rng.choice([self.rng.uniform(-2, 2), self.rng.uniform(-500, 500), self.rng.choice([0, 1])])
                     for n in names}
            va, vb = (compute(e, lambda p: point[p.name]) for e in (ea, eb))
            # and in floats, as Firefox computes calc(): a spelling may cancel there (k * (1 - x) as k - k * x)
            fa, fb = (compute(e, lambda p: point[p.name], single=True) for e in (ea, eb))
            if not _close(va, vb) or not _close_single(fa, fb):
                shown = ', '.join(f'{n}={v:.4g}' for n, v in list(point.items())[:6])
                how = '' if not _close(va, vb) else ' in floats'
                return 'differ', f'{(va, vb) if not how else (fa, fb)!r}{how} at {shown}'
        return 'evaluated', ''


def _close(a: float, b: float) -> bool:
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    return a == b or abs(a - b) <= 1e-9 * max(abs(a), abs(b)) or abs(a - b) < 1e-12


def _close_single(a: float, b: float) -> bool:
    """Equal but for a float's rounding (a few ulps at each of a few dozen steps), relative to the operands' size
    rather than the result's: a difference of a few parts in 10^6 of 1 is rounding, of 64 is a lost value."""
    if math.isnan(a) or math.isnan(b) or math.isinf(a) or math.isinf(b):
        return (math.isnan(a) and math.isnan(b)) or a == b
    return abs(a - b) <= 1e-3 * max(1.0, abs(a), abs(b))


def canonical(e):
    """A key that is equal for expressions that differ only in the order of commutative operands."""
    if e.op == 'num':
        return ('n', round(e.value, 12))
    if e.op == 'prop':
        return ('p', e.value.name)
    if e.op == 'sum':
        return ('s', round(e.value, 12), tuple(sorted((round(c, 12), canonical(t)) for c, t in e.args)))
    if e.op == 'prod':
        return ('m', tuple(sorted((canonical(f), x) for f, x in e.args)))
    args = [canonical(a) for a in e.args]
    if e.value.name in ('min', 'max', 'hypot'):
        args.sort()
    return ('f', e.value.name, tuple(args))


_VAR = re.compile(r'var\(\s*(--[A-Za-z0-9_-]+)')


def _uses(rule_list) -> dict[str, set]:
    """Where each custom property is read: {name: {rule key, ...}}."""
    out: dict[str, set] = {}
    for key, decls in rule_list:
        for value in decls.values():
            for name in _VAR.findall(value):
                out.setdefault(name, set()).add(key)
    return out


def _inlined(mine, theirs, my_uses, their_uses) -> dict[tuple, dict[str, str]]:
    """Declarations only this side has that the other side inlined: read only within their own rule here, and
    neither declared nor read on the other side. {rule key: {name: value}}."""
    declared_there = {name for _, decls in theirs.items() for name in decls}
    out = {}
    for key, decls in mine.items():
        if key not in theirs:
            continue
        for name in decls.keys() - theirs[key].keys():
            if (name.startswith('--') and name not in declared_there and name not in their_uses
                    and my_uses.get(name, set()) <= {key}):
                out.setdefault(key, {})[name] = decls[name]
    return out


def compare_css(name: str, a: str, b: str, cmp: Comparer, tally: Counter, report: list[str]) -> None:
    ra, rb = rules(a), rules(b)
    da, db = dict(ra), dict(rb)
    ua, ub = _uses(ra), _uses(rb)
    in_a, in_b = _inlined(da, db, ua, ub), _inlined(db, da, ub, ua)   # declared only in A (B inlined it), and back
    gone = {n for m in (in_a, in_b) for d in m.values() for n in d}
    registration = lambda key: key[-1].startswith('@property') and key[-1].split()[1] in gone
    tally['inlined'] += len(gone)
    for key in da.keys() - db.keys():
        if not registration(key):
            report.append(f'{name}: rule only in A: {" ".join(key)[:120]}')
    for key in db.keys() - da.keys():
        if not registration(key):
            report.append(f'{name}: rule only in B: {" ".join(key)[:120]}')
    ordered = lambda key: not key[-1].startswith('@property')   # registrations: their order means nothing
    common_a = [k for k, _ in ra if k in db and ordered(k)]
    common_b = [k for k, _ in rb if k in da and ordered(k)]
    if common_a != common_b:
        first = next(i for i, (x, y) in enumerate(zip(common_a, common_b)) if x != y)
        report.append(f'{name}: rule order changed, first at {" ".join(common_a[first])[:120]}')
    for key in common_a:
        pa, pb = da[key], db[key]
        ia, ib = in_a.get(key, {}), in_b.get(key, {})
        for prop in pa.keys() - pb.keys() - ia.keys():
            report.append(f'{name}: {" ".join(key)[:80]}: {prop} only in A')
        for prop in pb.keys() - pa.keys() - ib.keys():
            report.append(f'{name}: {" ".join(key)[:80]}: {prop} only in B')
        for prop in pa.keys() & pb.keys():
            v, why = cmp.verdict(pa[prop], pb[prop], ia, ib)
            tally[v] += 1
            if v == 'differ':
                report.append(f'{name}: {" ".join(key)[:80]}: {prop}: {why}\n'
                              f'    A {pa[prop][:200]}\n    B {pb[prop][:200]}')


def main(dir_a: str, dir_b: str) -> int:
    files = sorted(set(os.listdir(dir_a)) | set(os.listdir(dir_b)))
    tally, report = Counter(), []
    for fn in files:
        if not (os.path.exists(os.path.join(dir_a, fn)) and os.path.exists(os.path.join(dir_b, fn))):
            report.append(f'{fn}: only in one of the runs')
            continue
        ja, jb = (json.load(open(os.path.join(d, fn))) for d in (dir_a, dir_b))
        cmp = Comparer()
        for field in sorted(set(ja) | set(jb)):
            if field in CSS_FIELDS:
                compare_css(f'{fn} {field}', ja.get(field, ''), jb.get(field, ''), cmp, tally, report)
            elif ja.get(field) != jb.get(field):
                report.append(f'{fn}: field {field} differs: {str(ja.get(field))[:80]} vs {str(jb.get(field))[:80]}')
    print(f'{len(files)} outputs; declarations: ' + ', '.join(
        f'{k} {tally[k]}' for k in ('identical', 'canonical', 'evaluated', 'differ', 'inlined')))
    per_output = Counter(line.split(' ', 1)[0].rstrip(':') for line in report)
    if per_output:
        print('findings per output: ' + ', '.join(f'{fn} {n}' for fn, n in sorted(per_output.items())))
    for line in report[:60]:
        print('  ' + line)
    if len(report) > 60:
        print(f'  … and {len(report) - 60} more')
    return 1 if report else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
