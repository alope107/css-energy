#!/usr/bin/env python3
"""The rigid-body solver shared by css-physics (src/gen3d.py) and css-fps (../../css-fps/src/gen.py).

A generator builds a model M (a SimpleNamespace: the Gen g, the bodies, the predicted state B, the current state cur,
the gate helpers AW/AS, the step h and the constants each stage names) and calls the stages in order:
  mass_props(BODIES, DENS)              masses and inertia
  predict_orientation(M, i, c, om)      a body's predicted orientation and, for a box, its axes (L0)
  broadphase(M, plane_mask, planes)     body/plane and pair flags, neighbourhood digests (L0); plane_mask(i, pl) may
                                        return a 0/1 expression that switches a body's plane contact off (css-fps:
                                        a portal's hole, a platform face out of reach); planes: the plane groups
                                        (the room's four by default); a group in M.DYN is a plane chosen per body and
                                        step: M.DYN[pl](i) gives its normal and depth (css-fps: a platform's face);
                                        one in M.CUSTOM is no plane: CUSTOM[pl] = (flag(i), contacts(i, level, gate))
                                        give its L0 flag and its contacts, [(depth, normal, offset)], solved as one
                                        patch as a plane's are (css-fps: a portal's rim)
  ray_cast(M, RO, RD, PK, skip=())      the pick ray against every sphere and box slab
  schedule(M)                           the Gauss-Seidel batches' levels
  contacts(M)                           narrowphase, touch flags, the solve: one element per batch (L1, LB ...)
  final_state(M)                        each body's final position, rotation and velocities (LF)
  body_writeback(M, new, LF, …)         the registers' next values and the sleep counters (LF)
  optimize(M)                           the inliner, minimal inheritance and shared names (returns decl_level)
and the emit and render helpers below. The stages from predict_orientation to body_writeback are written on cssgraph
(src/solver/, ../../shared/py/cssgraph/DESIGN.md §8): the functions here hand them the generators' values and their
declarations come back into the Gen in order, so the optimizer and emitter below still write the page. The vector
helpers on strings (mul, add, dot, …) are for the generators' own values until they move over too.
css-physics's docs/ARCHITECTURE.md explains the solver; tools/same-output.sh and tools/same-meaning.py check that a
change leaves both generators' output unchanged.
"""
import math, os, re, sys
from collections import OrderedDict
from types import SimpleNamespace
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simp import simplify as _simplify


# ---- expression helpers ------------------------------------------------------------
def f(v):
    if isinstance(v, str):
        return v
    s = repr(round(float(v), 9))
    return s[:-2] if s.endswith('.0') else s



class Gen:
    def __init__(self):
        self.props = OrderedDict()
        self.decl = []
        self.levels = 0

    def reg(self, name, inherits=True, syntax='<number>', init='0'):
        assert name not in self.props, name
        self.props[name] = (syntax, inherits, init)
        return f'var(--{name})'

    def P(self, name, expr, level, gate=None, syntax='<number>'):
        v = self.reg(name, True, syntax)
        self.decl.append((level, gate, name, expr))
        self.levels = max(self.levels, level + 1)
        return v

    def P3(self, name, exprs, level, gate=None):
        return tuple(self.P(name + c, e, level, gate) for c, e in zip('xyz', exprs))

    def A(self, name, expr, level, gate):
        """an alternative declaration of an already registered property under another gate"""
        assert name in self.props, name
        self.decl.append((level, gate, name, expr))


    def PE(self, name, expr, lev, gate, syntax='<number>'):
        """a prop, unless the expression simplifies to a constant or a plain (negated) alias"""
        s_ = _simplify(expr)
        if _ALIAS.match(s_):
            return s_ if ' ' not in s_ else f'({s_})'
        return self.P(name, expr, lev, gate, syntax)

    def P3E(self, name, exprs, lev, gate):
        return tuple(self.PE(name + c, e, lev, gate) for c, e in zip('xyz', exprs))


V = lambda n: f'var(--{n})'

_ALIAS = re.compile(r'^\(?(-?\d+(\.\d+)?(e-?\d+)?|(-1 \* )?var\(--[A-Za-z0-9_]+\))\)?$')


# ---- small vector algebra on expression strings ------------------------------------
def is0(e):
    return e in ('0', '-0', '0.0')


def mul(a, b):
    if is0(a) or is0(b):
        return '0'
    if a == '1':
        return b
    if b == '1':
        return a
    if a == '-1':
        return f'(-1 * {b})'
    if b == '-1':
        return f'(-1 * {a})'
    return f'{a} * {b}'


def add(*ts):
    ts = [t for t in ts if not is0(t)]
    return '(' + ' + '.join(ts) + ')' if ts else '0'


def sub(a, b):
    if is0(b):
        return a
    if is0(a):
        return f'(-1 * {b})'
    return f'({a} - {b})'


def dot(a, b):
    return add(*(mul(x, y) for x, y in zip(a, b)))


def cross(a, b):
    return (sub(mul(a[1], b[2]), mul(a[2], b[1])), sub(mul(a[2], b[0]), mul(a[0], b[2])),
            sub(mul(a[0], b[1]), mul(a[1], b[0])))


def vsub(a, b):
    return tuple(sub(x, y) for x, y in zip(a, b))


def vscale(a, s):
    return tuple(mul(x, s) for x in a)


def num3(v):
    return tuple(f(x) for x in v)



# ---- bodies --------------------------------------------------------------------------
def quat(ax=0.0, ay=0.0, az=0.0):
    """quaternion (w, x, y, z) for intrinsic rotations x, then y, then z (radians)"""
    def q(axis, a):
        s = math.sin(a / 2)
        return (math.cos(a / 2), axis[0] * s, axis[1] * s, axis[2] * s)
    def mul(a, b):
        aw, ax_, ay_, az_ = a; bw, bx, by, bz = b
        return (aw * bw - ax_ * bx - ay_ * by - az_ * bz, aw * bx + ax_ * bw + ay_ * bz - az_ * by,
                aw * by - ax_ * bz + ay_ * bw + az_ * bx, aw * bz + ax_ * by - ay_ * bx + az_ * bw)
    return mul(mul(q((0, 0, 1), az), q((0, 1, 0), ay)), q((1, 0, 0), ax))


def S(x, y, z, rot=(0, 0, 0), v=(0, 0, 0), w=(0, 0, 0)):
    return (x, y, z) + quat(*rot) + tuple(v) + tuple(w)


def mass_props(BODIES, DENS):
    """mass, inertia, bounding radius and their inverses, into each body dict"""
    for b in BODIES:
        d = DENS * b.get('dens', 1)
        if b['k'] == 'box':
            hx, hy, hz = b['h']
            b['m'] = d * 8 * hx * hy * hz
            b['I'] = (b['m'] / 3 * (hy * hy + hz * hz), b['m'] / 3 * (hx * hx + hz * hz), b['m'] / 3 * (hx * hx + hy * hy))
            b['R'] = math.sqrt(hx * hx + hy * hy + hz * hz)
        else:
            b['m'] = d * 4 / 3 * math.pi * b['r'] ** 3
            b['I'] = (0.4 * b['m'] * b['r'] ** 2,) * 3
            b['R'] = b['r']
        b['im'] = 1 / b['m']
        b['ii'] = tuple(1 / v for v in b['I'])



def predict_orientation(M, i, c, om):
    """body i's predicted orientation and, for a box, its axes in world space (L0): (q or None, axes or None).
    Ported to cssgraph: solver/state.py"""
    from solver.state import predict_orientation as ported
    return ported(M, i, c, om)


CORN = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]


def broadphase(M, plane_mask=None, planes=('F', 'C', 'X', 'Z')):
    """the body/plane groups and body pairs with their L0 flags, and the neighbourhood digests; returns the groups.
    planes: the plane groups, the room's (a name in WALLS is a wall pair) and any in PLANES (css-fps: its platforms'
    faces, each made finite by plane_mask). Ported to cssgraph: solver/broadphase.py"""
    from solver.broadphase import broadphase as ported
    return [gr.legacy() for gr in ported(M, plane_mask, planes)]


def rot_of(w_, x_, y_, z_):
    return [[f'1 - 2 * ({y_} * {y_} + {z_} * {z_})', f'2 * ({x_} * {y_} - {z_} * {w_})', f'2 * ({x_} * {z_} + {y_} * {w_})'],
            [f'2 * ({x_} * {y_} + {z_} * {w_})', f'1 - 2 * ({x_} * {x_} + {z_} * {z_})', f'2 * ({y_} * {z_} - {x_} * {w_})'],
            [f'2 * ({x_} * {z_} - {y_} * {w_})', f'2 * ({y_} * {z_} + {x_} * {w_})', f'1 - 2 * ({x_} * {x_} + {y_} * {y_})']]


def ray_cast(M, RO, RD, PK, skip=(), pre='g', axes=None):
    """the ray RO + t RD against every sphere and box slab (props gated PK, named pre…): (t per body, 1e9 for a miss
    or a skipped body; the boxes' current axes). axes: the axes an earlier cast returned (a second ray reuses them).
    Ported to cssgraph: solver/ray.py; this hands its values on as text"""
    from solver.bridge import Bridge
    from solver.ray import MISS, ray_cast as ported
    br = Bridge.of(M)
    t, CC = ported(M, RO, RD, PK, skip, pre, axes)
    return ([br.text(t[i]) if i in t else str(MISS) for i in range(M.N)],
            {i: [br.text3(a) for a in col] for i, col in CC.items()})


def schedule(M):
    """batch 0 = every body against the planes, then the round-robin pair rounds; their levels"""
    N = M.N
    # Gauss-Seidel schedule: batch 0 = every body's planes, then round-robin rounds in which each body
    # meets at most one other. Each batch is its own element (level LB + batch); a pair's contact
    # geometry is declared at its own batch level, next to its solve (one block instead of two).
    LB = 2
    _ring = list(range(N)) + ([None] if N % 2 else [])
    SCHED = []
    for _r in range(len(_ring) - 1):
        SCHED.append([(min(_ring[t], _ring[-1 - t]), max(_ring[t], _ring[-1 - t])) for t in range(len(_ring) // 2)
                      if _ring[t] is not None and _ring[-1 - t] is not None])
        _ring = [_ring[0]] + [_ring[-1]] + _ring[1:-1]
    # (planes first: solved last, a stack's floor push never reaches the bodies above it in the same
    # step and the stack settles into a state with phantom downward velocities that never sleeps)
    PLANE_LEV = LB
    PAIR_LEV = {pr: LB + 1 + r for r, rnd in enumerate(SCHED) for pr in rnd}
    return SimpleNamespace(LB=LB, SCHED=SCHED, PLANE_LEV=PLANE_LEV, PAIR_LEV=PAIR_LEV)


def contacts(M):
    """the narrowphase, touch flags and Gauss-Seidel solve (one element per batch, L1, LB ...), ported to cssgraph:
    solver/narrowphase.py, solver/solve.py; returns the final level and the running totals' readers"""
    from solver.narrowphase import Narrowphase
    from solver.solve import solve
    found = Narrowphase(M).run(M.groups)
    return solve(M, M.groups, found, pseudo_rotation=os.environ.get('PSEUDOROT', '1') == '1')


def final_state(M):
    """each body's final state (LF): position, rotation, velocities; returns {(i, field): value}. Ported to cssgraph:
    solver/state.py"""
    from solver.state import final_state as ported
    return ported(M)


# ---- inliner: substitute cheap or single-use properties into their consumers -----------
# measured in Chrome: a registered property costs ~2.3us, each var() reference ~0.7us.
# A property with r references used k times is worth inlining when k*r*0.7 < 2.3 + 0.7*(r + k).
INL_R, INL_K, INL_LEN = int(os.environ.get('INL_R', 1)), int(os.environ.get('INL_K', 1)), int(os.environ.get('INL_LEN', 200))


def inline_pass(g):
    keep = set()
    for lev, gate, name, expr in g.decl:
        if gate:
            keep.add(gate[0] if isinstance(gate, tuple) else gate)
    for name, (syn, inh, init) in g.props.items():
        if syn != '<number>' or name.startswith('N') or name in ('G',):
            keep.add(name)
    pat = re.compile(r'var\(--([A-Za-z0-9_]+)\)')
    changed = True
    rounds = 0
    while changed and rounds < int(os.environ.get('INL_ROUNDS', 2)):
        changed = False
        rounds += 1
        info = {name: (lev, gate, expr) for lev, gate, name, expr in g.decl}
        uses = {}
        for lev, gate, name, expr in g.decl:
            for m in pat.finditer(expr):
                uses.setdefault(m.group(1), []).append(name)
        dead = set()
        subst = {}
        for name, (lev, gate, expr) in info.items():
            if name in keep or name not in uses:
                continue
            users = uses[name]
            if any(u in subst or u in dead for u in users):
                continue
            k = len(users)
            r = expr.count('var(')
            if not (r <= INL_R and k <= INL_K and len(expr) <= INL_LEN):
                continue
            if any(info[u][0] != lev or info[u][1] != gate and gate is not None for u in users if u in info):
                continue
            if any(u not in info for u in users):
                continue
            subst[name] = f'({expr})'
            dead.add(name)
        if not subst:
            break
        newdecl = []
        for lev, gate, name, expr in g.decl:
            if name in dead:
                continue
            e2 = pat.sub(lambda m: subst.get(m.group(1), m.group(0)), expr)
            newdecl.append((lev, gate, name, e2))
        g.decl = newdecl
        for nm in dead:
            g.props.pop(nm, None)
        changed = True
    return rounds

def inline2(g):
    """substitute small or single-use props into consumers in the same (level, gate) block.
    A registered prop costs ~2.5us per pass on top of its tokens, so an alias like
    --x:calc(var(--y)) or a one-use intermediate is pure overhead."""
    TOKR = re.compile(r'var\(--[A-Za-z0-9_]+|-?\d+\.?\d*(?:e-?\d+)?|[+*/]|(?<=\s)-(?=\s)|[a-z]+\(')
    pat = re.compile(r'var\(--([A-Za-z0-9_]+)\)')
    ndecl = {}
    for lev, gate, name, expr in g.decl:
        ndecl[name] = ndecl.get(name, 0) + 1
    gates = set()
    for lev, gate, name, expr in g.decl:
        if gate:
            gates.add(gate[0] if isinstance(gate, tuple) else gate)
    info = {name: (lev, gate, expr) for lev, gate, name, expr in g.decl}
    uses = {}
    for idx, (lev, gate, name, expr) in enumerate(g.decl):
        for m in re.finditer(r'var\(--([A-Za-z0-9_]+)', expr):
            uses.setdefault(m.group(1), []).append(idx)
    subst = {}
    for name, (lev, gate, expr) in info.items():
        syn = g.props[name][0]
        if ndecl[name] != 1 or syn not in ('<number>', '<integer>') or name in gates or name.startswith('N') or name not in uses:
            continue
        us = uses[name]
        if any(g.decl[u][0] != lev or g.decl[u][1] != gate for u in us):
            continue
        if any(f'var(--{name},' in g.decl[u][3] for u in us):
            continue
        nt = len(TOKR.findall(expr)) + 1
        k = len(us)
        # prop ~ 3.5us + 0.3us per token (its own and each reference); inlined ~ k copies
        if k == 1 if os.environ.get('INL_ONLY1', '1') == '1' else 8.3 + nt + k > k * nt:
            subst[name] = expr
    # keep nesting shallow: a substituted body may mention at most one more level of substitutes
    MAXD = int(os.environ.get('INL_DEPTH', 2))
    while True:
        depth = {}
        def dep(nm, seen=()):
            if nm in depth:
                return depth[nm]
            d = 1 + max([dep(m.group(1), seen + (nm,)) for m in pat.finditer(subst[nm]) if m.group(1) in subst] or [0])
            depth[nm] = d
            return d
        bad = [nm for nm in subst if dep(nm) > MAXD]
        if not bad:
            break
        for nm in bad:
            subst.pop(nm, None)
    def expand(e):
        for _ in range(MAXD + 1):
            e = pat.sub(lambda m: f'({subst[m.group(1)]})' if m.group(1) in subst else m.group(0), e)
        return e
    out2 = [(lev, gate, name, expand(expr)) for lev, gate, name, expr in g.decl if name not in subst]
    left = [m.group(1) for _, _, _, e in out2 for m in pat.finditer(e) if m.group(1) in subst]
    assert not left, left[:5]
    g.decl = out2
    for nm in subst:
        g.props.pop(nm, None)
    return len(subst)


def optimize(M):
    """inline cheap props, make props non-inherited where no deeper level reads them, share names of level-local
    props; returns decl_level (each prop's first level)"""
    g = M.g
    if os.environ.get('INLINE2', '1') == '1':
        _k = inline2(g)
        print(f'inline2: removed {_k} props', file=sys.stderr)

    if os.environ.get('NOINLINE', '1') != '1':
        _n0 = len(g.decl)
        _r = inline_pass(g)
        print(f'inliner: {_n0} -> {len(g.decl)} props in {_r} rounds', file=sys.stderr)

    # ---- minimal inheritance -------------------------------------------------------------
    decl_level = {}
    for lev, gate, name, expr in g.decl:
        decl_level[name] = min(lev, decl_level.get(name, lev))
    need = set()
    for lev, gate, name, expr in g.decl:
        for ref in re.findall(r'var\(--([A-Za-z0-9_]+)', expr):
            if ref in decl_level and decl_level[ref] < lev:
                need.add(ref)
        gname = gate[0] if isinstance(gate, tuple) else gate
        if gname is not None and decl_level.get(gname, -1) < lev - 1:
            need.add(gname)
    for name in decl_level:
        if name.startswith('N'):
            need.add(name)
    need.add('G')
    for name, (syn, inh, init) in list(g.props.items()):
        if name in decl_level and name not in need:
            g.props[name] = (syn, False, init)

    # ---- shared names for level-local props -----------------------------------------------
    # A prop declared and read only on one batch level (a contact's intermediates) is invisible to every
    # other level (non-inherited), so the props of different levels can share names: the contacts of round
    # r and round r' reuse the same few thousand names instead of each pair registering its own (this
    # shrinks the stylesheet by a third at 64 bodies; @property rules alone were 12 MB).
    if os.environ.get('SHARE', '1') == '1':
        _lv_decl, _lv_ref, _gates = {}, {}, set()
        for lev, gate, name, expr in g.decl:
            _lv_decl.setdefault(name, set()).add(lev)
            for ref in re.findall(r'var\(--([A-Za-z0-9_]+)', expr):
                _lv_ref.setdefault(ref, set()).add(lev)
            if gate:
                _gates.add(gate[0] if isinstance(gate, tuple) else gate)
        _local = {}
        for name, levs in _lv_decl.items():
            syn, inh, init = g.props[name]
            if inh or syn not in ('<number>', '<integer>') or name in _gates or name[0] in 'NG' or len(levs) != 1:
                continue
            lev = next(iter(levs))
            if lev < 2 or not _lv_ref.get(name, set()) <= {lev}:
                continue
            _local[name] = (lev, syn, init)
        _cnt, _ren = {}, {}
        for name, (lev, syn, init) in _local.items():
            key = (lev, syn, init)
            k = _cnt.get(key, 0); _cnt[key] = k + 1
            _ren[name] = f"z{'i' if syn == '<integer>' else 'n'}{k}"
        for name in _ren:
            g.props.pop(name)
        for name, (lev, syn, init) in _local.items():
            g.props.setdefault(_ren[name], (syn, False, init))
        _pat = re.compile(r'var\(--([A-Za-z0-9_]+)')
        g.decl = [(lev, gate, _ren.get(name, name), _pat.sub(lambda m: 'var(--' + _ren.get(m.group(1), m.group(1)), expr))
                  for lev, gate, name, expr in g.decl]
        print(f'shared names: {len(_ren)} level-local props -> {len(set(_ren.values()))} names', file=sys.stderr)

    return decl_level



# ---- emit -------------------------------------------------------------------------------
def property_css(g):
    """an @property rule per registered prop"""
    out = []
    for name, (syn, inh, init) in g.props.items():
        if syn == '*':
            out.append(f"@property --{name}{{syntax:'*';inherits:{'true' if inh else 'false'}}}")
        else:
            out.append(f"@property --{name}{{syntax:'{syn}';inherits:{'true' if inh else 'false'};initial-value:{init}}}")
    return out


def register_keyframes(REGS):
    """the clock, and a keyframes rule per register mapping its view timeline onto its value range"""
    return ['@keyframes clk{from{--now:0}to{--now:100}}'] + \
        [f'@keyframes q{ri}{{from{{--{rn}:{f(lo)}}}to{{--{rn}:{f(hi)}}}}}' for ri, (rn, nn, lo, hi) in enumerate(REGS)]


# Named gates: a container query that names a container no ancestor has is rejected almost for free, while an
# ordinary style() query costs ~2.5us per rule per pass whether it matches or not. L0 and L1 carry the container name
# b<i> only while body i is awake or near an awake body, and every rule belonging to body i, or to a pair whose lower
# index is i, names b<i>: the rules of a sleeping neighbourhood cost nothing at all. (Rules at level >= 2 then
# evaluate their gate on L1, which holds every gate value: they are all computed at L0/L1 and inherited.)
OWN_PATTERNS = (r'^np(\d+)_\d+$', r'^tcp(\d+)_\d+$', r'^p(\d+)_\d+(uA|uB|ov)$', r'^nw(\d+)[FCXZ]$', r'^(?:tw|nb|ac|as)(\d+)$')


def make_rule(g, decl_level, ownset='01234', ownlev=999, boolq=False):
    """rule(lev, gate, declarations): the block for one level and gate, as an @container rule (named after the gate's
    owner body, when it has one)"""
    own_rx = [re.compile(p) for i_, p in enumerate(OWN_PATTERNS) if str(i_) in ownset]

    def owner(gn):
        for rx in own_rx:
            m = rx.match(gn)
            if m:
                return int(m.group(1))
        return None
    # flags tested against a value other than 0 or 1 somewhere are not 0/1 flags: BOOLQ must not shorten their gates
    multi = {gt[0] for _l, gt, _n, _e in g.decl if isinstance(gt, tuple) and len(gt) == 2 and isinstance(gt[1], (int, float))
             and gt[1] not in (0, 1)}

    def rule(lev, gate, ds):
        r = f'#L{lev}{{{";".join(ds)}}}'
        if gate is None:
            return r
        gn, gv = gate if isinstance(gate, tuple) else (gate, 1)
        own = owner(gn) if lev <= ownlev and lev >= 1 else None
        if own is not None:
            assert decl_level.get(gn, -1) <= 1, gn
        # style(--flag) is true iff the registered flag differs from its initial 0: the same test as
        # style(--flag: 1) for a 0/1 flag, at about 0.4 us per rule instead of 0.7
        # (only for real 0/1 flags: GIr holds the held body's index + 1, and style(--GIr) for body 0's block was true
        # whenever ANY body was held, so dragging anything also pulled body 0; tools/statcheck.py, grabtest.js)
        q = f'style(--{gn})' if boolq and gv == 1 and gn not in multi and g.props.get(gn, ('', '', '0'))[2] == '0' else f'style(--{gn}: {gv})'
        return f'@container {f"b{own} " if own is not None else ""}{q}{{{r}}}'
    return rule


def container_names(N):
    """#L0's names: body i's container name b<i> while it's awake or near an awake body"""
    names = ' '.join(f'var(--A{i})' for i in range(N))
    return '#L0{' + ''.join(f'--A{i}:if(style(--ac{i}: 1): b{i}; style(--nb{i}: 1): b{i}; else: );' for i in range(N)) + f'--AN:q {names}}}'


def canon(st):
    st = list(st)
    if st[3] < 0:       # q and -q are the same rotation; keep qw >= 0
        st[3:7] = [-x for x in st[3:7]]
    return st


def on_floor(st, b):
    """a body placed at rest on the floor (it may start asleep)"""
    if any(abs(v) > 1e-9 for v in st[7:]):
        return False
    if b['k'] == 'box':
        w_, x_, y_, z_ = st[3:7]
        r1 = (2 * (x_ * y_ + w_ * z_), 1 - 2 * (x_ * x_ + z_ * z_), 2 * (y_ * z_ - w_ * x_))
        ext = sum(abs(a) * h for a, h in zip(r1, b['h']))
    else:
        ext = b['r']
    return abs(st[1] + ext) < 0.5


def register_css(g, REGS, HS, lbl):
    """each register element holds two registers, one per axis (top and left in a scroller HS square): half the
    elements, and an element that moves costs its view timelines about as much as one. The timeline names are
    declared on a nest of small wrappers (.ts > .ts > ...) rather than one ancestor: a restyled element with view
    timelines looks its names up in the scope lists, and short lists make that ~3x cheaper (it's paid by every
    register element on every pass). Returns (css lines, number of register elements, number of .ts wrappers)."""
    def rpos(ri):
        rn, nn, lo, hi = REGS[ri]
        src = f'var(--{nn}, var(--{rn}))' if g.props.get(nn, ('',))[0] == '*' else f'var(--{nn})'
        return f'calc(({HS} - clamp(0, ({src} - {f(lo)}) / {f(hi - lo)}, 1) * {HS + 1}) * 1px)'
    nel = (len(REGS) + 1) // 2
    nts = max(1, -(-nel // 24))
    out = [lbl.section('Registers (#r0, #r1, …)', f'{len(REGS)} registers, two per element: its top and left are the next state, its view timelines read them back'),
           lbl.group('Timeline scopes (.ts wrappers)')]
    for s_ in range(nts):
        ks = range(s_ * 24, min(nel, s_ * 24 + 24))
        out.append(f'#ts{s_}{{timeline-scope:' + ','.join(f'--t{ri}' for k in ks for ri in (2 * k, 2 * k + 1) if ri < len(REGS)) + '}')
    out.append(lbl.group('Register positions'))
    for k in range(nel):
        a, b = 2 * k, 2 * k + 1
        if b < len(REGS):
            out.append(f'#r{k}{{view-timeline:--t{a} block,--t{b} inline;top:{rpos(a)};left:{rpos(b)}}}')
        else:
            out.append(f'#r{k}{{view-timeline:--t{a} block;top:{rpos(a)}}}')
    return out, nel, nts


# ---- render -----------------------------------------------------------------------------
# Each body's wrapper animates its own pose from the registers' view timelines into generic NON-inherited props
# (--Rx.. --Rk, --Rg). Changing non-inherited values don't restyle descendants; only children that ask with an
# explicit `inherit` are recomputed, which is ~3x cheaper than letting inherited registered props flow into every face.
LIGHT = (-0.35, -1.0, 0.5)
_ln = math.sqrt(sum(c * c for c in LIGHT))
LIGHT = tuple(c / _ln for c in LIGHT)
FACES = [  # (axis k, sign, css transform to place the face, width axis, height axis)
    (2, 1, 'translateZ({hz})', 0, 1), (2, -1, 'rotateY(180deg) translateZ({hz})', 0, 1),
    (0, 1, 'rotateY(90deg) translateZ({hx})', 2, 1), (0, -1, 'rotateY(-90deg) translateZ({hx})', 2, 1),
    (1, -1, 'rotateX(90deg) translateZ({hy})', 0, 2), (1, 1, 'rotateX(-90deg) translateZ({hy})', 0, 2),
]
RF = [('x', 'Rx'), ('y', 'Ry'), ('z', 'Rz'), ('qx', 'Ri'), ('qy', 'Rj'), ('qz', 'Rk')]


def pose_keyframes(REGS, N):
    """a keyframes rule per pose register (v<ri>: the register onto --Rx … --Rk) and the held body's (--Rg); RIDX"""
    RIDX = {rn: ri for ri, (rn, nn, lo, hi) in enumerate(REGS)}
    out = []
    for i in range(N):
        for fl, rp in RF:
            ri = RIDX[f'{fl.upper()}{i}']
            out.append(f'@keyframes v{ri}{{from{{--{rp}:{f(REGS[ri][2])}}}to{{--{rp}:{f(REGS[ri][3])}}}}}')
    gi = RIDX['GI']
    out.append(f'@keyframes v{gi}{{from{{--Rg:{f(REGS[gi][2])}}}to{{--Rg:{f(REGS[gi][3])}}}}}')
    return out, RIDX


def body_pose(i, b, RIDX, sel):
    """body i's wrapper (sel 'w'/'b' prefixed '#' for ids or '.' for classes): its pose animations and colour, and the
    held highlight"""
    ris = [RIDX[f'{fl.upper()}{i}'] for fl, rp in RF] + [RIDX['GI']]
    base = ';'.join(f'--{rp}:var(--i{fl}{i})' for fl, rp in RF)
    return (f'{sel}w{i}{{animation-name:{",".join(f"v{r}" for r in ris)};animation-timeline:{",".join(f"--t{r}" for r in ris)};'
            f'{base};--c:{b["col"]}}}{sel}b{i}{{--sel:calc(1 - min(1, abs(var(--Rg) - {i + 1})))}}')


def box_faces(i, b, sel, also=''):
    """a box's six faces: their size and placement rules (also: more selectors sharing them, '{fi}' filled in) and
    their markup"""
    css, html = [], []
    for fi, (k, sg, tf, wa, ha) in enumerate(FACES):
        wv, hv = 2 * b['h'][wa], 2 * b['h'][ha]
        hx, hy, hz = b['h']
        t = tf.format(hx=f'{f(hx)}px', hy=f'{f(hy)}px', hz=f'{f(hz)}px')
        css.append(f'{sel}b{i} .f{fi}{also.format(fi=fi)}{{width:{f(wv)}px;height:{f(hv)}px;margin:{f(-hv / 2)}px 0 0 {f(-wv / 2)}px;transform:{t}}}')
        html.append(f'<i class="f f{fi}"></i>')
    return css, ''.join(html)


def shadow_size(i, b, sel):
    R_ = b['R'] if b['k'] == 'sph' else max(b['h'][0], b['h'][2]) * 1.1
    return f'{sel}s{i}{{width:{f(2 * R_)}px;height:{f(2 * R_)}px;margin:{f(-R_)}px 0 0 {f(-R_)}px}}'


def face_lighting(sel_mix):
    """box face lighting: the world normal of face (axis k, sign) is sign * column k of R. Returns the .bx rule (its
    tint while held: sel_mix, a colour and percentage at --sel 1), the faces' rule and each face's lighting term"""
    LIT, LAMS = [], []
    for fi, (k, sg, tf, wa, ha) in enumerate(FACES):
        lam = ' + '.join(f'var(--r{rr}{k}) * {f(sg * LIGHT[rr])}' for rr in range(3))
        LAMS.append(lam)
        LIT.append(f'--k{fi}:color-mix(in oklab,var(--cs) calc((0.42 + 0.58 * max(0, {lam})) * 100%),#07080a)')
    col, pct = sel_mix
    return ('.bx{--cs:color-mix(in oklab,var(--c),' + f'{col} calc(var(--sel) * {pct}%));' + ';'.join(LIT) + '}',
            ''.join(f'.bx .f{fi}{{--k{fi}:inherit;background:var(--k{fi})}}' for fi in range(6)), LAMS)


# ---- shared page CSS (rigid3d.css) --------------------------------------------------------
def expand_css(text):
    """text with each /*rigid3d.css: NAME*/ line replaced by rigid3d.css's block NAME"""
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rigid3d.css')).read()
    parts = re.split(r'\n/\* @block (\S+) \*/\n', src)
    blocks = {parts[k]: parts[k + 1].rstrip('\n') for k in range(1, len(parts), 2)}
    out = re.sub(r'/\*rigid3d\.css: (\S+)\*/', lambda m: blocks[m.group(1)], text)
    assert 'rigid3d.css:' not in out, 'unknown rigid3d.css block'
    return out


# ---- the model, the gates, the per-body registers -------------------------------------------
MODEL = ('g', 'BODIES', 'N', 'B', 'cur', 'AW', 'AS', 'h', 'STEP', 'L0', 'L1', 'MARGIN', 'PLANES', 'WALLS', 'WX', 'WZ', 'MU',
         'E', 'BOUNCE_THR', 'SLOP', 'MAXCORR', 'SHOCK', 'ROLL', 'ROLLB', 'PATCHW', 'PATCHB', 'PATCHC', 'SLEEP_DX', 'SLEEP_DA')


def model(ns):
    """the model the stages read, from a generator's namespace (its globals())"""
    return SimpleNamespace(**{k: ns[k] for k in MODEL})


def AW(i, v=1):
    """gate: body i is awake and this pass advances time (v=0: awake, but this pass doesn't)"""
    return (f'ac{i}', v)


def AS(i):
    """gate: body i is asleep and this pass advances time (wake checks only)"""
    return (f'as{i}', 1)


def register_body_flags(g, N):
    for i in range(N):
        g.reg(f'SC{i}')
        g.reg(f'aw{i}', syntax='<integer>')
        g.reg(f'ac{i}', syntax='<integer>')   # awake and this pass advances time: simulate
        g.reg(f'as{i}', syntax='<integer>')   # asleep and this pass advances time: wake checks only
        g.reg(f'rd{i}', syntax='<integer>')   # ready: still for K passes, awake
        g.reg(f'mf{i}', syntax='<integer>')   # moving: stillness count just reset
        g.reg(f'nr{i}', syntax='<integer>')   # not ready


def time_budget(STEP):
    """#LT's time budget declarations (ported to cssgraph: solver/clock.py)"""
    from solver.clock import time_budget_css
    return time_budget_css(STEP)


def body_readback(i, FIELDS):
    """#LS: body i's state from its registers, a declaration per line (qw rederived: quaternions are kept with qw >= 0)"""
    out = []
    for fl in FIELDS:
        if fl == 'qw':
            out.append(f'--QW{i}:calc(sqrt(max(0, 1 - var(--QX{i}) * var(--QX{i}) - var(--QY{i}) * var(--QY{i}) - var(--QZ{i}) * var(--QZ{i}))));')
        else:
            out.append(f'--{fl.upper()}{i}:var(--i{fl}{i});')
    return out


def body_writeback(M, new, LF, FIELDS, SLEEP_K, wake=None):
    """each body's writeback values N* (the registers' next state) and its sleep counter; wake: a flag whose 1 wakes
    every body. Ported to cssgraph: solver/state.py"""
    from solver.state import writeback
    writeback(M, new, LF, FIELDS, SLEEP_K, wake)


def body_registers(N, FIELDS, RANGES, SLEEP_K):
    """the bodies' registers: sleep counters, then each body's state but qw"""
    regs = [(f'SC{i}', f'NSC{i}', 0, SLEEP_K + 4) for i in range(N)]
    for i in range(N):
        for fl in FIELDS:
            if fl == 'qw':      # derived: qw = sqrt(1 - |v|^2), quaternions kept with qw >= 0
                continue
            lo, hi = RANGES[fl]
            regs.append((f'{fl.upper()}{i}', f'N{fl}{i}', lo, hi))
    return regs
