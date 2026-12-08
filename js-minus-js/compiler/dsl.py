"""dsl.py — the compiler's integer arithmetic on cssgraph (../../shared/py/cssgraph): Python over symbolic values that
prints as CSS and evaluates in Python the way Chrome computes it.

Semantics are those of registered <integer> custom properties: every value is an integer, division is floor division by
a positive constant (round(down, x / k)), mod takes the divisor's sign. Booleans are 0/1 (cssgraph flags: the caller
vouches, as before). A value read through var() keeps 6 significant digits (cssgraph's model), so keep words below 10^6.

A Ctx runs a straight-line program under a guard (predicated execution): set() under a guard becomes ite(guard, new, old),
so branches compose without control flow; a block whose guard is the constant 0 isn't run at all (Ctx.when). Every
non-trivial value is materialised as a temp (SSA), which becomes one CSS declaration; inline() then puts the temps used
once back into their users.

The values are cssgraph expressions (hash-consed: identity is equality); the leaves are S(n) (state as inherited from the
parent level), I(n) (per-level input) and T(n) (a temp on this level), each an <integer> property. css2() prints one with
cssgraph's printer, the caller naming the leaves; Ctx.run_python() runs the program compiled by cssgraph's pyfn.
"""
import os, sys
from dataclasses import dataclass
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
from cssgraph import expr as X, pyfn
from cssgraph.css import value as _css_value
from cssgraph.expr import FLAG, INTEGER, Expr, equal, flag, max_, min_, round_, unequal, where
from cssgraph.program import Prop


@dataclass(eq=False)
class Leaf(Prop):
    """A leaf's property: op is 'S', 'I' or 'T'."""
    op: str = ''

# The leaves of the program being built: a Ctx starts a new set. cssgraph keeps each result on its first argument (its
# memo table), so a leaf shared with the programs built after it would keep every node they built on it alive.
_LEAVES = {}
def _leaf(op, n, kind=INTEGER):
    p = _LEAVES.get((op, n, kind))
    if p is None: p = _LEAVES[(op, n, kind)] = Leaf(n, kind, op=op)
    return p.leaf
def _key(p): return (p.op, p.name)          # where a leaf's value lives in run_python's env

def lift(x):
    if type(x) is Expr: return x
    return X.num(int(x))                     # (bools and ints alike)
def K(v): return X.num(int(v))
def S(n): return _leaf('S', n)               # state var as inherited from the parent level
def I(n): return _leaf('I', n)               # per-level input
def T(n, kind=INTEGER): return _leaf('T', n, kind)    # temp on this level (a flag's temp is a flag: FLAG)
def isK(x, v=None): return x.op == 'num' and (v is None or x.value == v)
def kv(x):
    """a constant's value, as an int"""
    assert x.op == 'num', x
    return int(x.value)
def leaf_name(x):
    """(kind, name) of a leaf S / I / T, else None"""
    return (x.value.op, x.value.name) if x.op == 'prop' and isinstance(x.value, Leaf) else None

def _flag(x):
    x = lift(x)
    return x if x.op == 'num' or x.kind == FLAG else flag(x)

def add(*xs): return X.add(*map(lift, xs))
def sub(a, b): return lift(a) - lift(b)
def mul(a, b): return X.mul(lift(a), lift(b))
def fdiv(a, k): return lift(a) if k == 1 else round_(lift(a) / k, mode='down')
def mod(a, k): return X.mod(lift(a), k)
def mn(*xs): return min_(*map(lift, xs))
def mx(*xs): return max_(*map(lift, xs))
def eq(a, b): return equal(lift(a), lift(b))
def ne(a, b): return unequal(lift(a), lift(b))
def lt(a, b): return lift(a) < lift(b)
def le(a, b): return lift(a) <= lift(b)
def gt(a, b): return lift(a) > lift(b)
def ge(a, b): return lift(a) >= lift(b)
def not_(a): return X.invert(_flag(a))
def and_(*xs):
    xs = [_flag(x) for x in xs]
    if any(isK(x, 0) for x in xs): return X.ZERO
    xs = [x for x in xs if not isK(x, 1)]
    if not xs: return X.ONE
    r = xs[0]
    for x in xs[1:]: r = X.both(r, x)
    return r
def or_(*xs):
    xs = [_flag(x) for x in xs]
    if any(isK(x, 1) for x in xs): return X.ONE
    xs = [x for x in xs if not isK(x, 0)]
    if not xs: return X.ZERO
    return xs[0] if len(xs) == 1 else max_(*xs)
def ite(c, a, b): return where(_flag(c), lift(a), lift(b))
def inrange(x, lo, hi): return and_(ge(x, lo), le(x, hi))
def anyeq(x, vals): return or_(*[eq(x, v) for v in vals])

# ---------------- CSS
def css2(n, ref):
    """n as a registered <integer>'s value; ref(kind, name) -> how a leaf S / I / T is read ('var(--...)'). Products
    print their factors in text order (canonical): variants that build alike print alike, and ccpage5 merges them."""
    return _css_value(n, '<integer>', ref=lambda p: ref(p.op, p.name), small=True, canonical=True)

def size(n):
    """nodes in n's printed text"""
    return 1 + sum(size(c) for c in n.children())

# ---------------- predicated program context
class Ctx:
    def __init__(self, state, inputs):
        global _LEAVES
        _LEAVES = {}             # this program's own leaves (S(), I(), T() build them from here on)
        self.state = list(state); self.inputs = list(inputs)
        self.cur = {n: S(n) for n in self.state}
        self.g = K(1)
        self.temps = []          # (name, node) in order
        self.memo = {}; self.names = set()
        self.tleaf = {}          # temp name -> its leaf (a flag's temp is a flag)
        self.nt = 0
    def mat(self, node, hint='t'):
        node = lift(node)
        if node.op in ('num', 'prop'): return node
        t = self.memo.get(node)
        if t is not None: return t
        name = f'{hint}_{self.nt}' if hint[-1:].isdigit() else f'{hint}{self.nt}'; self.nt += 1     # (ska2 + 10 is not ska + 210)
        assert name not in self.names, name
        t = self.memo[node] = self.tleaf[name] = T(name, FLAG if node.kind == FLAG else INTEGER)
        self.names.add(name); self.temps.append((name, node))
        return t
    def v(self, n): return self.cur[n]
    def set(self, n, val, hint=None):
        new = ite(self.g, lift(val), self.cur[n])
        self.cur[n] = self.mat(new, hint or n.replace('[', '_').replace(']', '') + '_')
    def when(self, cond):
        """for _ in ctx.when(cond): a guarded block. Its body runs once under the guard cond and the guard before, or not at
        all when that guard is the constant 0: everything it would do is then a no-op (set() keeps the old value, records carry
        a 0 valid flag), and skipping it is most of a specialised program's build time. (Python can't skip a with block's
        body, hence a loop.) So a value bound in a block isn't defined after it: compute what's needed outside the block
        before it, or keep its uses inside."""
        g = self.mat(and_(self.g, cond), 'g')
        if SKIP and isK(g, 0): return
        old, self.g = self.g, g
        yield
        self.g = old
    def dce(self, keep):
        """drop temps not reachable from the final state or from the temps named in keep"""
        live = set(keep); byname = dict(self.temps)
        stack = list(self.cur.values()) + [byname[n] for n in keep]
        while stack:
            for x in stack.pop().walk():
                ln = leaf_name(x)
                if ln and ln[0] == 'T' and ln[1] not in live: live.add(ln[1]); stack.append(byname[ln[1]])
        self.temps = [(n, x) for n, x in self.temps if n in live]
    def inline(self, keep):
        """a temp used once (by another temp or the final state) and not named in keep goes into its user's expression: one CSS
        declaration fewer, the same arithmetic (every operation keeps integers, so a registered value's rounding changes nothing)"""
        uses = {}
        for x in [x for _, x in self.temps] + list(self.cur.values()): _count_temps(x, uses)
        one = {n for n, _ in self.temps if uses.get(n) == 1 and n not in keep}
        sub, memo = {}, {}
        temps = []
        for n, x in self.temps:
            x = X.substitute(x, sub, memo) if sub else x
            if n in one:
                leaf = self.tleaf[n]; sub[leaf] = x
                if leaf.kind != FLAG: sub[flag(leaf)] = flag(x)     # (read as a flag: _flag(), ite's condition)
            else: temps.append((n, x))
        self.temps = temps; self.cur = {k: X.substitute(v, sub, memo) if sub else v for k, v in self.cur.items()}
    def run_python(self, env):
        """env: {('S', n): v, ('I', n): v} -> ({state: value}, env + {('T', name): value}). Runs the program compiled by
        cssgraph's pyfn; DSLEVAL=interp evaluates it with cssgraph's evaluator instead (evaluate.compute, the model checked
        against Chrome), DSLEVAL=both runs both and stops at the first difference."""
        if self._fn is None or self._fn[0] is not self.temps or self._fn[1] is not self.cur:
            vals, res = self._program()
            run = (lambda env: pyfn.interpret(vals, res, env, _key)) if EVAL == 'interp' else pyfn.compile_fn(vals, res, _key, check=EVAL == 'both')
            self._fn = (self.temps, self.cur, run)
        return self._fn[2](env)
    _fn = None
    def _program(self):
        """for pyfn: the temps as (property, expression), the state as results (an output temp, appended without mat(),
        gets an <integer> property: nothing reads it)"""
        return ([(self.tleaf.get(n, T(n)).value, x) for n, x in self.temps], [(n, INTEGER, self.cur[n]) for n in self.state])
    def pysrc(self):
        """the source of f(env) returning ({state: value}, env + {('T', name): value}) (cssgraph.pyfn)"""
        return pyfn.python_source(*self._program(), _key)

def _count_temps(e, uses):
    """uses[name] += how many times temp `name` appears in e's printed text (a shared node prints once per use)"""
    mult = {e.id: 1}
    for x in reversed(e.walk()):            # parents before children
        m = mult.get(x.id)
        if not m: continue
        ln = leaf_name(x)
        if ln:
            if ln[0] == 'T': uses[ln[1]] = uses.get(ln[1], 0) + m
            continue
        for c in x.children(): mult[c.id] = mult.get(c.id, 0) + m

EVAL = os.environ.get('DSLEVAL', 'py')
SKIP = os.environ.get('DSLSKIP', '1') == '1'     # 0: run blocks whose guard is 0 too (the reference for tools/skipcheck.py)
