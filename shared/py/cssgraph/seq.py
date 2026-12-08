"""A straight-line program over named variables, with branches as guarded blocks (predicated execution).

    s = Seq(state=['n', 'acc'], inputs=['x'])
    for _ in s.when(gt(s.I('x'), 0)):
        s.set('acc', add(s.v('acc'), s.I('x')))
        s.set('n', add(s.v('n'), 1))
    s.dce(keep=()); s.inline(keep=())
    new, env = s.run_python({('S', 'n'): 0, ('S', 'acc'): 5, ('I', 'x'): 3})     # ({'n': 1, 'acc': 8}, …)

The program is one element's worth of declarations: there is no control flow, so a branch is a guard. `set()` under a
guard g becomes `ite(g, new, old)`, so branches compose; `when(c)` opens a block under `c` and the guard before. Every
non-trivial value is materialised as a temp (`mat()`: SSA, one declaration each, hash-consed so an equal value is the
same temp); `dce()` drops the temps the result doesn't need and `inline()` puts the temps used once back into their
users. The values are integers (`ints`).

Leaves: `S(n)`, a state variable's value as the program starts (on the parent element, say); `I(n)`, an input; and the
temps. Each is a property of this program's own (a `Leaf`: its `role` is 'S', 'I' or 'T'), so nothing outlives it:
cssgraph keeps each constructor's result on its first argument (`expr._memo_call`), and a leaf shared between programs
would keep everything later programs built on it alive. The caller names the leaves when printing (`css()`); `env` in
`run_python` is keyed by (role, name).

A guarded block is `for _ in s.when(c):`, a loop that runs once, or not at all where its guard is the constant 0:
everything it would do is then a no-op (set() keeps the old value, records made under a 0 guard are dropped), and
skipping it is most of a specialised program's build time (js-minus-js: 94%). Python can't skip a with block's body,
hence the loop. A name bound inside the block is unbound after it where the block didn't run: bind a default before it,
and read it only under a condition that implies the block's guard, so the program is the same either way (`skip=False`
runs every block: the reference to check against).
"""
from __future__ import annotations

from dataclasses import dataclass

from . import pyfn
from .css import value as _css_value
from .expr import FLAG, INTEGER, Expr, flag, substitute
from .ints import K, ite, isK, lift, and_
from .program import Prop


@dataclass(eq=False)
class Leaf(Prop):
    """A Seq's property: role 'S' (a state variable's starting value), 'I' (an input) or 'T' (a temp)."""
    role: str = ''


def _key(p: Leaf):
    return (p.role, p.name)          # where a leaf's value lives in run_python's env


def leaf_of(x: Expr):
    """(role, name) of a Seq's leaf, else None"""
    return (x.value.role, x.value.name) if x.op == 'prop' and isinstance(x.value, Leaf) else None


def css(x: Expr, ref) -> str:
    """x as a registered <integer>'s value; ref(role, name) -> how a leaf is read ('var(--…)'). Products print their
    factors in text order (canonical), so programs built alike print alike whatever order their nodes were made in."""
    return _css_value(x, '<integer>', ref=lambda p: ref(p.role, p.name), small=True, canonical=True)


class Seq:
    def __init__(self, state, inputs=(), *, skip: bool = True, evaluator: str = 'py'):
        """state: the variables (each starts as S(name)); inputs: their names (documentation: I() takes any name).
        skip=False runs blocks whose guard is the constant 0 too; evaluator: run_python's backend, 'py' (pyfn's
        compiled function), 'interp' (pyfn.interpret, the model evaluate.py checks against Chrome) or 'both' (both,
        stopping at the first difference)."""
        self._leaves = {}
        self.state, self.inputs = list(state), list(inputs)
        self.skip, self.evaluator = skip, evaluator
        self.cur = {n: self.S(n) for n in self.state}
        self.g = K(1)
        self.temps = []          # (name, expression) in order
        self.memo = {}           # expression -> its temp's leaf
        self.tleaf = {}          # temp name -> its leaf (a flag's temp is a flag)
        self.nt = 0
        self._fn = None

    # ---- leaves
    def leaf(self, role: str, name: str, kind=INTEGER) -> Expr:
        p = self._leaves.get((role, name, kind))
        if p is None: p = self._leaves[(role, name, kind)] = Leaf(name, kind, role=role)
        return p.leaf
    def S(self, n): return self.leaf('S', n)
    def I(self, n): return self.leaf('I', n)
    def T(self, n, kind=INTEGER): return self.leaf('T', n, kind)

    # ---- building
    def mat(self, node, hint='t') -> Expr:
        """node as a temp (a constant or a leaf as itself); an equal node is the same temp"""
        node = lift(node)
        if node.op in ('num', 'prop'): return node
        t = self.memo.get(node)
        if t is not None: return t
        name = f'{hint}_{self.nt}' if hint[-1:].isdigit() else f'{hint}{self.nt}'; self.nt += 1     # (ska2 + 10 is not ska + 210)
        assert name not in self.tleaf, name
        t = self.memo[node] = self.tleaf[name] = self.T(name, FLAG if node.kind == FLAG else INTEGER)
        self.temps.append((name, node))
        return t
    def named(self, name: str, node) -> Expr:
        """an output: a temp under a name of the caller's (dce and inline keep it when named in their keep)"""
        assert name not in self.tleaf, name
        self.temps.append((name, lift(node))); t = self.tleaf[name] = self.T(name)
        return t
    def v(self, n) -> Expr:
        return self.cur[n]
    def set(self, n, val, hint=None):
        """n := val where the guard holds"""
        new = ite(self.g, lift(val), self.cur[n])
        self.cur[n] = self.mat(new, hint or n.replace('[', '_').replace(']', '') + '_')
    def setif(self, n, c, val):
        """n := val where c and the guard hold: one temp, where a when() block would add a guard temp"""
        self.cur[n] = self.mat(ite(and_(self.g, c), lift(val), self.cur[n]), n + '_')
    def when(self, cond):
        """for _ in s.when(cond): a guarded block, run once under cond and the guard before, or not at all where that
        is the constant 0 (and self.skip). See the module's docstring."""
        g = self.mat(and_(self.g, cond), 'g')
        if self.skip and isK(g, 0): return
        old, self.g = self.g, g
        yield
        self.g = old

    # ---- finishing
    def dce(self, keep):
        """drop temps not reachable from the final state or from the temps named in keep"""
        live = set(keep); byname = dict(self.temps)
        stack = list(self.cur.values()) + [byname[n] for n in keep]
        while stack:
            for x in stack.pop().walk():
                ln = leaf_of(x)
                if ln and ln[0] == 'T' and ln[1] not in live: live.add(ln[1]); stack.append(byname[ln[1]])
        self.temps = [(n, x) for n, x in self.temps if n in live]
    def inline(self, keep):
        """a temp used once (by another temp or the final state) and not named in keep goes into its user's expression:
        one declaration fewer, the same arithmetic (every operation keeps integers, so a registered value's rounding
        changes nothing)"""
        uses = {}
        for x in [x for _, x in self.temps] + list(self.cur.values()): _count_temps(x, uses)
        one = {n for n, _ in self.temps if uses.get(n) == 1 and n not in keep}
        sub, memo = {}, {}
        temps = []
        for n, x in self.temps:
            x = substitute(x, sub, memo) if sub else x
            if n in one:
                leaf = self.tleaf[n]; sub[leaf] = x
                if leaf.kind != FLAG: sub[flag(leaf)] = flag(x)     # (read as a flag: ints._flag(), ite's condition)
            else: temps.append((n, x))
        self.temps = temps; self.cur = {k: substitute(v, sub, memo) if sub else v for k, v in self.cur.items()}

    # ---- running
    def run_python(self, env):
        """env: {('S', n): v, ('I', n): v} -> ({state: value}, env + {('T', name): value})"""
        if self._fn is None or self._fn[0] is not self.temps or self._fn[1] is not self.cur:
            vals, res = self._program()
            run = ((lambda env: pyfn.interpret(vals, res, env, _key)) if self.evaluator == 'interp'
                   else pyfn.compile_fn(vals, res, _key, check=self.evaluator == 'both'))
            self._fn = (self.temps, self.cur, run)
        return self._fn[2](env)
    def pysrc(self) -> str:
        """the source of f(env) returning ({state: value}, env + {('T', name): value}) (cssgraph.pyfn)"""
        return pyfn.python_source(*self._program(), _key)
    def _program(self):
        """for pyfn: the temps as (property, expression), the state as results"""
        return ([(self.tleaf[n].value, x) for n, x in self.temps], [(n, INTEGER, self.cur[n]) for n in self.state])


def _count_temps(e: Expr, uses: dict):
    """uses[name] += how many times temp `name` appears in e's printed text (a shared node prints once per use)"""
    mult = {e.id: 1}
    for x in reversed(e.walk()):            # parents before children
        m = mult.get(x.id)
        if not m: continue
        ln = leaf_of(x)
        if ln:
            if ln[0] == 'T': uses[ln[1]] = uses.get(ln[1], 0) + m
            continue
        for c in x.children(): mult[c.id] = mult.get(c.id, 0) + m
