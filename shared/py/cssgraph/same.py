"""same.py — do two stylesheets compute the same thing, where their text differs?

    python3 -m cssgraph.same A.css B.css [--kind integer] [--points 200]      (from shared/py)

For a generator whose output changes spelling but must not change meaning (a port to cssgraph, a refactor). Rules are
matched by their at-rule conditions, selector and occurrence; each custom property's value is

  identical   the same text
  canonical   the same expression once parsed (one cssgraph node: hash-consing and its simplifications)
  evaluated   different expressions with the same value at --points random points: each var() an input, its values
              drawn from the constants that style() queries compare it with (so every if() branch is taken), the
              expressions' own constants and their neighbours (so their equality tests hold sometimes), 0 and 1 (most
              inputs are flags), small integers and words of any size; NaN equals NaN. Two if()s with the same
              conditions are compared branch by branch, each branch at points of its own
  inlined     a declaration one side has and the other doesn't, read only inside its own rule: it is substituted into
              that rule's other declarations before they are compared
  differ      none of these: printed with a point where they differ
  unparsed    text that differs and that cssgraph.parse can't read (not compared)

Rules on one side only, a changed rule order and non-custom declarations that differ are reported too. Exit 1 if
anything differs or is unparsed. --kind: what an input is (integer: the registered <integer> properties of
js-minus-js's pages; number: any real).
"""
from __future__ import annotations

import argparse
import math
import random
import re
import sys
from collections import defaultdict

from . import expr as X
from .evaluate import compute
from .parse import ParseError, parse
from .program import Prop


def rules(text: str) -> list[tuple[tuple[str, ...], str]]:
    """[(path: the at-rule preludes and the selector, body)] for every rule with declarations, in order"""
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    out, stack, i, start = [], [], 0, 0
    while i < len(text):
        ch = text[i]
        if ch in '"\'':                              # (a string, its escapes skipped: "\"")
            i += 1
            while text[i] != ch: i += 2 if text[i] == '\\' else 1
            i += 1; continue
        if ch == '{':
            stack.append((text[start:i].strip(), i + 1)); start = i + 1
        elif ch == '}':
            prelude, body0 = stack.pop()
            body = text[body0:i]
            if '{' not in body and body.strip():
                out.append((tuple(p for p, _ in stack) + (' '.join(prelude.split()),), body))
            start = i + 1
        elif ch == ';' and not stack:
            start = i + 1                            # (@import, @charset)
        i += 1
    return out


def declarations(body: str) -> dict[str, str]:
    """{property: value} of a rule's body (the last of repeated properties)"""
    out, depth, cur = {}, 0, []
    for ch in body + ';':
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ';' and depth == 0:
            d = ''.join(cur).strip(); cur = []
            if ':' in d:
                k, v = d.split(':', 1); out[k.strip()] = ' '.join(v.split())
        else:
            cur.append(ch)
    return out


def keyed(text: str) -> dict:
    """{(path, occurrence): declarations}, in order"""
    seen, out = defaultdict(int), {}
    for path, body in rules(text):
        n = seen[path]; seen[path] += 1
        out[(path, n)] = declarations(body)
    return out


class Compare:
    def __init__(self, kind: str = 'integer', points: int = 200, seed: int = 1):
        self.kind, self.points, self.rng = (X.INTEGER if kind == 'integer' else X.NUMBER), points, random.Random(seed)
        self.props: dict[str, Prop] = {}
        self.queried: dict[str, set] = defaultdict(set)

    def leaf(self, name: str) -> X.Expr:
        if name not in self.props: self.props[name] = Prop(name, self.kind)
        return self.props[name].leaf

    def parse(self, value: str, defs: dict[str, str], seen=()) -> X.Expr:
        """value parsed, a var() of a name in defs replaced by that declaration's (parsed the same way)"""
        def resolve(name, fallback):
            if name in defs and name not in seen:
                return self.parse(defs[name], defs, seen + (name,))
            return self.leaf(name) if fallback is None else X.var_or(self.leaf(name), fallback)
        return parse(value, resolve)

    def draw(self, name: str, consts: list) -> float:
        r = self.rng.random(); q = self.queried.get(name)
        if q and r < 0.3: return self.rng.choice(sorted(q))
        if consts and r < 0.5: return self.rng.choice(consts)
        if r < 0.6: return self.rng.randint(0, 1)
        if self.kind == X.NUMBER: return self.rng.uniform(-1000, 1000)
        if r < 0.8: return self.rng.randint(-3, 40)
        if r < 0.9: return self.rng.randint(0, 32767)
        return self.rng.randint(-(1 << 19), (1 << 19) - 1)

    def same_value(self, a: X.Expr, b: X.Expr):
        """None if a and b agree at every point, else a point where they don't"""
        if (a.op == b.op == 'fn' and a.value is b.value and a.value.name == 'cond' and
                all(x is y for x, y in zip(a.args, b.args) if x.op == 'prop')):
            for x, y in zip(a.args, b.args):              # (the same conditions: branch by branch)
                if x is not y:
                    bad = self.same_value(x, y)
                    if bad: return bad
            return None
        names = sorted({p.value.name for e in (a, b) for p in e.walk() if p.op == 'prop'})
        consts = sorted({c for e in (a, b) for n in e.walk() if n.op == 'num' for c in (n.value - 1, n.value, n.value + 1)
                         if self.kind == X.NUMBER or c == int(c)})
        for _ in range(self.points):
            env = {n: self.draw(n, consts) for n in names}
            read = lambda p: env.get(p.name, 0.0)
            va, vb = compute(a, read), compute(b, read)
            if not (va == vb or (math.isnan(va) and math.isnan(vb)) or
                    (self.kind == X.NUMBER and abs(va - vb) <= 1e-9 * max(1.0, abs(va), abs(vb)))):
                return env, va, vb
        return None

    def run(self, ta: str, tb: str, out=print) -> dict:
        A, B = keyed(ta), keyed(tb)
        for t in (ta, tb):
            for n, k in re.findall(r'style\(--([\w-]+):\s*(-?\d+(?:\.\d+)?)\)', t): self.queried[n].add(float(k))
        tally = defaultdict(int)
        def report(kind, where, what=''):
            tally[kind] += 1
            if kind in ('differ', 'unparsed', 'only in A', 'only in B', 'order'): out(f'{kind}: {where}{": " + what if what else ""}')
        for k in A.keys() - B.keys(): report('only in A', ' / '.join(k[0]))
        for k in B.keys() - A.keys(): report('only in B', ' / '.join(k[0]))
        common = [k for k in A if k in B]
        if common != [k for k in B if k in A]: report('order', 'the rules common to both come in a different order')
        for k in common:
            da, db = A[k], B[k]; where = ' / '.join(k[0])
            ca, cb = {n for n in da if n.startswith('--')}, {n for n in db if n.startswith('--')}
            # a custom property one side only, read only in its own rule: substituted there
            onlya = {n[2:]: da[n] for n in ca - cb}; onlyb = {n[2:]: db[n] for n in cb - ca}
            for n in onlya: report('inlined', where, n)
            for n in onlyb: report('inlined', where, n)
            for n in sorted(set(da) | set(db)):
                if n[2:] in onlya or n[2:] in onlyb: continue
                va, vb = da.get(n), db.get(n)
                if va is None or vb is None:
                    report('only in A' if vb is None else 'only in B', where, n); continue
                if va == vb and not onlya and not onlyb:
                    report('identical', where); continue
                if not n.startswith('--'):
                    report('identical' if va == vb else 'differ', where, f'{n}: {va!r} vs {vb!r}'); continue
                try:
                    ea, eb = self.parse(va, onlya), self.parse(vb, onlyb)
                except (ParseError, RecursionError) as e:
                    report('identical' if va == vb else 'unparsed', where, f'{n}: {e}'); continue
                if ea is eb:
                    report('identical' if va == vb else 'canonical', where); continue
                bad = self.same_value(ea, eb)
                if bad is None:
                    report('evaluated', where)
                else:
                    env, x, y = bad
                    report('differ', where, f'{n} = {x} vs {y} at {env}')
        return tally


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('a'); ap.add_argument('b')
    ap.add_argument('--kind', default='integer', choices=('integer', 'number'))
    ap.add_argument('--points', type=int, default=200)
    o = ap.parse_args(argv)
    t = Compare(o.kind, o.points).run(open(o.a).read(), open(o.b).read())
    bad = sum(t[k] for k in ('differ', 'unparsed', 'only in A', 'only in B', 'order'))
    print(('FAIL ' if bad else 'PASS ') + f'{o.a} vs {o.b}: ' + ', '.join(f'{v} {k}' for k, v in sorted(t.items())))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
