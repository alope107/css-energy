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
  optimize(M)                           the inliner, minimal inheritance and shared names (returns decl_level)
and the emit and render helpers below. css-physics's docs/ARCHITECTURE.md explains the solver; tools/same-output.sh checks that a
change leaves both generators' output byte-identical.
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
    """body i's predicted orientation (boxes; a sphere's is integrated once at the end) and, for a box, its rotation
    matrix's columns: (q or None, col or None)"""
    g, BODIES, AW, STEP, h, L0, L1 = M.g, M.BODIES, M.AW, M.STEP, M.h, M.L0, M.L1
    b = BODIES[i]
    qw, qx, qy, qz = c['qw'], c['qx'], c['qy'], c['qz']
    wx, wy, wz = om
    hh = f(0.5 * STEP)
    qn = (f'{qw} - {hh} * ({wx} * {qx} + {wy} * {qy} + {wz} * {qz})',
          f'{qx} + {hh} * ({qw} * {wx} + {wy} * {qz} - {wz} * {qy})',
          f'{qy} + {hh} * ({qw} * {wy} + {wz} * {qx} - {wx} * {qz})',
          f'{qz} + {hh} * ({qw} * {wz} + {wx} * {qy} - {wy} * {qx})')
    # predicted orientation is left unnormalized (the final one is normalized); box rotation
    # matrices divide by |q|^2 instead
    if b['k'] == 'box':
        q = [g.P(f'q{i}{k}', e, L0, AW(i)) for k, e in zip('wxyz', qn)]
        for k in 'wxyz':
            g.A(f'q{i}{k}', c['q' + k], L0, AW(i, 0))
    else:
        q = None    # a sphere's orientation never enters a collision: integrate once at the end
    col = None
    if b['k'] == 'box':
        w_, x_, y_, z_ = q
        il = g.P(f'il{i}', f'2 / ({w_} * {w_} + {x_} * {x_} + {y_} * {y_} + {z_} * {z_})', L0, AW(i))
        R = [[f'1 - {il} * ({y_} * {y_} + {z_} * {z_})', f'{il} * ({x_} * {y_} - {z_} * {w_})', f'{il} * ({x_} * {z_} + {y_} * {w_})'],
             [f'{il} * ({x_} * {y_} + {z_} * {w_})', f'1 - {il} * ({x_} * {x_} + {z_} * {z_})', f'{il} * ({y_} * {z_} - {x_} * {w_})'],
             [f'{il} * ({x_} * {z_} - {y_} * {w_})', f'{il} * ({y_} * {z_} + {x_} * {w_})', f'1 - {il} * ({x_} * {x_} + {y_} * {y_})']]
        Rv = [[g.P(f'R{i}{r}{cc}', R[r][cc], L0, AW(i)) for cc in range(3)] for r in range(3)]
        for r in range(3):
            for cc in range(3):
                g.A(f'R{i}{r}{cc}', R[r][cc], L1, f'nb{i}')
        g.A(f'il{i}', f'2 / ({w_} * {w_} + {x_} * {x_} + {y_} * {y_} + {z_} * {z_})', L1, f'nb{i}')
        col = [tuple(Rv[r][k] for r in range(3)) for k in range(3)]   # body axes in world
    return q, col


CORN = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]


def broadphase(M, plane_mask=None, planes=('F', 'C', 'X', 'Z')):
    """the body/plane groups and body pairs with their L0 flags, and the neighbourhood digests; returns the groups.
    planes: the plane groups, the room's (a name in WALLS is a wall pair) and any in PLANES (css-fps: its platforms'
    faces, each made finite by plane_mask)"""
    g, AS, AW, B, BODIES, L0, MARGIN, N, PLANES, WALLS, WX, WZ = (M.g, M.AS, M.AW, M.B, M.BODIES, M.L0, M.MARGIN, M.N, M.PLANES, M.WALLS, M.WX, M.WZ)
    DYN = getattr(M, 'DYN', None) or {}
    CUS = getattr(M, 'CUSTOM', None) or {}
    groups = []
    for i in range(N):
        for pl in planes:
            if pl in CUS and CUS[pl][0](i) is None:
                continue
            if pl in DYN and DYN[pl](i) is None:       # (css-fps: a platform slot body i doesn't have)
                continue
            groups.append(dict(id=f'w{i}{pl}', a=i, b=None, plane=pl))
    for x in range(N):
        for y in range(x + 1, N):
            groups.append(dict(id=f'p{x}_{y}', a=x, b=y, plane=None))

    for gr in groups:
        a, bb, pl = gr['a'], gr['b'], gr['plane']
        Ra = BODIES[a]['R']
        gr['l0touch'] = False
        if pl:
            # planes: the exact touch test is cheap (support of a box along n), so the broadphase flag
            # is the touch flag and there is no narrowphase block at all
            if pl in CUS:
                # a custom contact group (css-fps: a portal's rim): CUSTOM[pl] = (flag(i), contacts(i, level, gate));
                # flag(i) is its L0 flag (None: no group for body i), contacts() its [(depth, normal, offset)]
                e = CUS[pl][0](a)
            elif pl in DYN:
                # a plane chosen per body and step (css-fps: a platform's face): DYN[pl](i) gives its normal and
                # the depth d0 = n . (P0 - p), as props
                nn, d0 = DYN[pl](a)
                if BODIES[a]['k'] == 'box':
                    e = add(d0, *(mul(f(BODIES[a]['h'][k]), f"abs({dot(nn, B[a]['col'][k])})") for k in range(3)))
                else:
                    e = add(f(BODIES[a]['r']), d0)
            else:
                if pl in WALLS:
                    ax_ = WALLS[pl]
                    half = WX if pl == 'X' else WZ
                    d0 = f"(abs({B[a]['p'][ax_]}) - {half})"
                else:
                    n, P0 = PLANES[pl]
                    d0 = dot(num3(n), vsub(num3(P0), B[a]['p']))
                    ax_ = [k for k in range(3) if n[k]][0]
                if BODIES[a]['k'] == 'box':
                    e = add(d0, *(mul(f(BODIES[a]['h'][k]), f"abs({B[a]['col'][k][ax_]})") for k in range(3)))
                else:
                    e = add(f(BODIES[a]['r']), d0)
            gr['l0touch'] = True
        elif BODIES[a]['k'] == 'sph' and BODIES[bb]['k'] == 'sph':
            dv = vsub(B[a]['p'], B[bb]['p'])
            e = f"{f(BODIES[a]['r'] + BODIES[bb]['r'])} - hypot({', '.join(dv)})"
            gr['l0touch'] = True
        else:
            rr = Ra + BODIES[bb]['R'] + MARGIN
            dv = vsub(B[a]['p'], B[bb]['p'])
            e = f"{f(rr)} - hypot({', '.join(dv)})"
        gr['flag'] = f'n{gr["id"]}'
        mask = plane_mask(a, pl) if pl and plane_mask else None
        g.P(gr['flag'], f'sign(max(0, {e}))' + (f' * (1 - {mask})' if mask else ''), L0, AW(a), syntax='<integer>')
        if not pl:
            g.A(gr['flag'], f'sign(max(0, {e}))', L0, AW(bb))
    # Neighbourhood digests. Each awake body j sums its near flags into decimal words (body i is digit
    # i % 6 of word i // 6; a registered number survives var() with 6 significant digits, so a word holds
    # six bodies, each counting up to 9 awake neighbours). Summing the words over all bodies (asleep ones
    # contribute nothing: their words are undeclared) tells every body at once whether an awake body is
    # near it, whether a moving one is, and whether one that isn't ready to sleep is: one digit each
    # instead of a sum over every possible partner per body.
    NW = (N + 5) // 6
    pflag = {(gr['a'], gr['b']): gr['flag'] for gr in groups if not gr['plane']}
    fl_ = lambda i, j: V(pflag[(min(i, j), max(i, j))])
    for j in range(N):
        for m in range(NW):
            terms = [mul(fl_(i, j), str(10 ** (i % 6))) for i in range(6 * m, min(N, 6 * m + 6)) if i != j]
            if terms:
                g.P(f'nm{j}_{m}', ' + '.join(terms), L0, AW(j))
    for m in range(NW):
        ws = [V(f'nm{j}_{m}') for j in range(N) if (f'nm{j}_{m}') in g.props]
        g.P(f'SN{m}', ' + '.join(ws), L0, ('mix', 1))
        g.P(f'SP{m}', ' + '.join(f'{w} * var(--mf{j})' for j, w in zip([j for j in range(N) if f'nm{j}_{m}' in g.props], ws)), L0, ('mix', 1))
        g.P(f'SB{m}', ' + '.join(f'{w} * var(--nr{j})' for j, w in zip([j for j in range(N) if f'nm{j}_{m}' in g.props], ws)), L0, ('anyrd', 1))
    dig = lambda S, i: f'sign(mod(round(down, var(--{S}{i // 6}) / {10 ** (i % 6)}), 10))'
    for i in range(N):
        g.P(f'pk{i}', dig('SP', i), L0, AS(i), syntax='<integer>')    # asleep, near a body that is moving
        g.P(f'bk{i}', dig('SB', i), L0, (f'rd{i}', 1), syntax='<integer>')   # ready, touching one that isn't
        g.P(f'nb{i}', dig('SN', i), L0, AS(i), syntax='<integer>')   # asleep, near an awake body (all-pairs digest)

    return groups


def rot_of(w_, x_, y_, z_):
    return [[f'1 - 2 * ({y_} * {y_} + {z_} * {z_})', f'2 * ({x_} * {y_} - {z_} * {w_})', f'2 * ({x_} * {z_} + {y_} * {w_})'],
            [f'2 * ({x_} * {y_} + {z_} * {w_})', f'1 - 2 * ({x_} * {x_} + {z_} * {z_})', f'2 * ({y_} * {z_} - {x_} * {w_})'],
            [f'2 * ({x_} * {z_} - {y_} * {w_})', f'2 * ({y_} * {z_} + {x_} * {w_})', f'1 - 2 * ({x_} * {x_} + {y_} * {y_})']]


def ray_cast(M, RO, RD, PK, skip=(), pre='g', axes=None):
    """the ray RO + t RD against every sphere and box slab (props gated PK, named pre…): (t per body, 1e9 for a miss
    or a skipped body; the boxes' current axes). axes: the axes an earlier cast returned (a second ray reuses them)"""
    g, BODIES, cur = M.g, M.BODIES, M.cur
    boxes = [i for i, b in enumerate(BODIES) if b['k'] == 'box' and i not in skip]
    CC = dict(axes) if axes is not None else {}
    for i in boxes:
        if i in CC:
            continue
        R = rot_of(*(cur[i][k] for k in ('qw', 'qx', 'qy', 'qz')))
        Rv = [[g.P(f'{pre}R{i}{r}{c}', R[r][c], 0, PK) for c in range(3)] for r in range(3)]
        CC[i] = [tuple(Rv[r][k] for r in range(3)) for k in range(3)]
    tvals = []
    for i, b in enumerate(BODIES):
        c = cur[i]
        pc = tuple(c[a] for a in 'xyz')
        if i in skip:
            tvals.append('1000000000')
            continue
        if b['k'] == 'sph':
            oc_ = vsub(RO, pc)
            bq = g.P(f'{pre}b{i}', dot(oc_, RD), 0, PK)
            dd = dot(RD, RD)
            cc = f"{dot(oc_, oc_)} - {f(b['r'] ** 2)}"
            disc = g.P(f'{pre}d{i}', f'{bq} * {bq} - {dd} * ({cc})', 0, PK)
            t = f'(-1 * {bq} - sqrt(max({disc}, 0))) / {dd}'
            hit = f'sign(max(0, {disc})) * sign(max(0, {t}))'
            tv = g.P(f'{pre}t{i}', f'{hit} * {t} + (1 - {hit}) * 1000000000', 0, PK)
        else:
            col = CC[i]
            rel = vsub(RO, pc)
            ol = [g.P(f'{pre}o{i}{k}', dot(col[k], rel), 0, PK) for k in range(3)]
            dl = [g.P(f'{pre}q{i}{k}', dot(col[k], RD), 0, PK) for k in range(3)]
            ts1, ts2 = [], []
            for k in range(3):
                hk = b['h'][k]
                ds = f'(max(abs({dl[k]}), 0.000000001) * (sign({dl[k]}) + 1 - abs(sign({dl[k]}))))'
                t1 = g.P(f'{pre}s{i}{k}', f'({-hk} - {ol[k]}) / {ds}', 0, PK)
                t2 = g.P(f'{pre}e{i}{k}', f'({hk} - {ol[k]}) / {ds}', 0, PK)
                ts1.append(f'min({t1}, {t2})'); ts2.append(f'max({t1}, {t2})')
            tn = g.P(f'{pre}n{i}', f"max({', '.join(ts1)})", 0, PK)
            tf = g.P(f'{pre}f{i}', f"min({', '.join(ts2)})", 0, PK)
            hit = f'sign(max(0, {tf} - {tn})) * sign(max(0, {tn}))'
            tv = g.P(f'{pre}t{i}', f'{hit} * {tn} + (1 - {hit}) * 1000000000', 0, PK)
        tvals.append(tv)
    return tvals, CC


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
    """narrowphase (L1), touch flags, the Gauss-Seidel solve (one element per batch); returns the final level and the
    running totals' readers"""
    g, AW, B, BODIES, BOUNCE_THR, E, L0, L1, MAXCORR, MU, N, PATCHB, PATCHC, PATCHW, PLANES, ROLL, ROLLB, SHOCK, SLOP, STEP, WALLS, WX, WZ, groups, h = (M.g, M.AW, M.B, M.BODIES, M.BOUNCE_THR, M.E, M.L0, M.L1, M.MAXCORR, M.MU, M.N, M.PATCHB, M.PATCHC, M.PATCHW, M.PLANES, M.ROLL, M.ROLLB, M.SHOCK, M.SLOP, M.STEP, M.WALLS, M.WX, M.WZ, M.groups, M.h)
    LB, SCHED, PLANE_LEV, PAIR_LEV = M.sched.LB, M.sched.SCHED, M.sched.PLANE_LEV, M.sched.PAIR_LEV
    DYN = getattr(M, 'DYN', None) or {}
    CUS = getattr(M, 'CUSTOM', None) or {}
    PE, P3E = g.PE, g.P3E
    LC = L1
    # ---- narrowphase (L1) ---------------------------------------------------------------
    for gr in groups:
        gate = gr['flag']
        a, bb, pl = gr['a'], gr['b'], gr['plane']
        gid = gr['id']
        gr['cd'] = []

        def add_contact(cp, a_, b_, dd, n, pt, act=None, lev=L1, gt=None, prop=True):
            actv = g.P(cp + 'a', act or f'sign(max(0, {dd}))', lev, gt or gate, syntax='<integer>') if prop else act
            gr['cd'].append(dict(a=a_, bb=b_, dd=dd, n=n, pt=pt, act=actv, sg=cp + 'a'))

        ka = BODIES[a]['k']
        LP = PLANE_LEV if pl else PAIR_LEV[(a, bb)]
        if pl:
            if pl in CUS:
                cl = CUS[pl][1](a, LP, gate)
                for j, (dd, nn, roff) in enumerate(cl):
                    add_contact(f'{gid}c{j}', a, None, dd, nn, tuple(add(pa, o) for pa, o in zip(B[a]['p'], roff)), '1', prop=False)
                    if len(cl) == 1:
                        gr['cd'][-1]['roff'] = roff
                continue
            if pl in DYN:
                nn, d0e = DYN[pl](a)
            elif pl in WALLS:
                ax_ = WALLS[pl]
                sgw = g.P(f'{gid}sg', f"-1 * sign({B[a]['p'][ax_]})", LP, gate)
                nn = tuple(sgw if k == ax_ else '0' for k in range(3))
                d0e = f"abs({B[a]['p'][ax_]}) - {WX if pl == 'X' else WZ}"
            else:
                n, P0 = PLANES[pl]
                nn = num3(n)
                d0e = dot(nn, vsub(num3(P0), B[a]['p']))
            if ka == 'box' and PATCHW == 'soft':
                # one contact at a soft support patch: per box axis k, e_k = h_k (n . col_k) is half the
                # depth difference between the box's two faces across that axis. The deepest corner is
                # d0 + sum |e_k|; the patch centre sits -sign(e_k) h_k * w_k along each axis, with
                # w_k = |e_k| / (PATCHC + depth - |e_k|): the even-weighted centroid of the penetrating
                # corners of a box that rests (nearly) flat, the corner itself once it stands on it
                col = B[a]['col']
                hb = BODIES[a]['h']
                d0 = PE(f'{gid}d0', d0e, LP, gate)
                e = [g.P(f'{gid}e{k}', mul(f(hb[k]), dot(nn, col[k])), LP, gate) for k in range(3)]
                dm = g.P(f'{gid}dm', add(d0, *(f'abs({e[k]})' for k in range(3))), LP, gate)
                ok = [g.P(f'{gid}o{k}', f'-1 * sign({e[k]}) * {f(hb[k])} * min(1, abs({e[k]}) / max({PATCHC} + {dm} - abs({e[k]}), 0.000001))', LP, gate)
                      for k in range(3)]
                add_contact(f'{gid}c0', a, None, dm, nn, None, '1', prop=False)
                gr['cd'][-1]['roff'] = tuple(add(*(mul(ok[k], col[k][c]) for k in range(3))) for c in range(3))
            elif ka == 'box':
                # corner j = p + sum_k s_jk h_k col_k, so its depth is affine in the corner signs:
                # dd_j = d0 - sum_k s_jk e_k with e_k = h_k (n . col_k); no corner positions needed
                col = B[a]['col']
                d0 = PE(f'{gid}d0', d0e, LP, gate)
                e = [g.P(f'{gid}e{k}', mul(f(BODIES[a]['h'][k]), dot(nn, col[k])), LP, gate) for k in range(3)]
                for j, sg in enumerate(CORN):
                    dd = add(d0, *(mul(f(-s_), e[k]) for k, s_ in enumerate(sg)))
                    add_contact(f'{gid}c{j}', a, None, dd, nn, None, f'sign(max(0, {dd}))', prop=False)
                    gr['cd'][-1]['cs'] = sg
            else:
                rr = BODIES[a]['r']
                dd = add(f(rr), f'({d0e})')
                roff = tuple(mul(nk, f(-rr)) for nk in nn)
                add_contact(f'{gid}c0', a, None, dd, nn, tuple(add(pa, o) for pa, o in zip(B[a]['p'], roff)),
                            '1', prop=False)
                gr['cd'][-1]['roff'] = roff
            continue
        kb = BODIES[bb]['k']
        if ka == 'sph' and kb == 'sph':
            ra, rb = BODIES[a]['r'], BODIES[bb]['r']
            dv = vsub(B[a]['p'], B[bb]['p'])
            tg = gate     # the broadphase flag is already the touch test
            dist = g.P(f'{gid}di', f"max(hypot({', '.join(dv)}), 0.000001)", LP, tg)
            n = g.P3(f'{gid}n', tuple(f'{t} / {dist}' for t in dv), LP, tg)
            dd = f'({f(ra + rb)} - {dist})'
            add_contact(f'{gid}c0', a, bb, dd, n, tuple(sub(pa, mul(nk, f(ra))) for pa, nk in zip(B[a]['p'], n)),
                        '1', prop=False)
            gr['cd'][-1]['roff'] = tuple(mul(nk, f(-ra)) for nk in n)
        elif ka != kb:
            si, bi = (a, bb) if ka == 'sph' else (bb, a)
            r_ = BODIES[si]['r']
            hb = BODIES[bi]['h']
            col = B[bi]['col']
            rel = vsub(B[si]['p'], B[bi]['p'])
            tg = f'tc{gid}'
            l = [g.P(f'{gid}l{k}', dot(col[k], rel), L1, gate) for k in range(3)]
            e = [g.P(f'{gid}e{k}', f'{l[k]} - clamp({-hb[k]}, {l[k]}, {hb[k]})', L1, gate) for k in range(3)]
            dist = g.P(f'{gid}di', f"hypot({', '.join(e)})", L1, gate)
            # touching iff the closest point is within r (a centre inside the box has dist 0)
            gr['touch'] = f'sign(max(0, {f(r_)} - {dist}))'
            o = g.P(f'{gid}o', f'sign({dist})', LP, tg)
            pen = [f'({hb[k]} - abs({l[k]}))' for k in range(3)]
            fx = g.P(f'{gid}fx', f'sign(max(0, min({pen[1]}, {pen[2]}) - {pen[0]}))', LP, tg)
            fy = g.P(f'{gid}fy', f'(1 - {fx}) * sign(max(0, {pen[2]} - {pen[1]}))', LP, tg)
            fz = f'(1 - {fx} - {fy})'
            fl_ = (fx, fy, fz)
            nl = [f'({o} * {e[k]} / max({dist}, 0.000001) + (1 - {o}) * {fl_[k]} * sign({l[k]}))' for k in range(3)]
            dd = g.P(f'{gid}d', f"{o} * ({r_} - {dist}) + (1 - {o}) * ({r_} + min({', '.join(pen)}))", LP, tg)
            n = g.P3(f'{gid}n', tuple(add(*(mul(nl[k], col[k][c]) for k in range(3))) for c in range(3)), LP, tg)
            add_contact(f'{gid}c0', si, bi, dd, n, tuple(sub(pa, mul(nk, f(r_))) for pa, nk in zip(B[si]['p'], n)),
                        '1', prop=False)
            gr['cd'][-1]['roff'] = tuple(mul(nk, f(-r_)) for nk in n)
        else:
            # box vs box: C[k][m] = axis k of a . axis m of bb
            cA, cB = B[a]['col'], B[bb]['col']
            C = [[g.P(f'{gid}C{k}{m}', dot(cA[k], cB[m]), L1, gate) for m in range(3)] for k in range(3)]
            refs = {}
            for Rb, Ib in ((a, bb), (bb, a)):
                rp = f'{gid}r{Rb}'
                Crow = (lambda k, m: C[k][m]) if Rb == a else (lambda k, m: C[m][k])   # axis k of R . axis m of I
                hR, hI = BODIES[Rb]['h'], BODIES[Ib]['h']
                colR = B[Rb]['col']
                rel = vsub(B[Ib]['p'], B[Rb]['p'])
                o_ = [g.P(f'{rp}o{k}', dot(colR[k], rel), L1, gate) for k in range(3)]
                ov = [f"({hR[k]} + {add(*(mul(f(hI[m]), f'abs({Crow(k, m)})') for m in range(3)))} - abs({o_[k]}))" for k in range(3)]
                ovv = [g.P(f'{rp}v{k}', ov[k], L1, gate) for k in range(3)]
                ovm = g.P(f'{rp}om', f"min({', '.join(ovv)})", L1, gate)
                # everything else about this reference face is only needed if it is the one in use
                ug = f'{gid}uA' if Rb == a else f'{gid}uB'
                fx = g.P(f'{rp}fx', f'sign(max(0, min({ovv[1]}, {ovv[2]}) - {ovv[0]}))', LP, ug)
                fy = g.P(f'{rp}fy', f'(1 - {fx}) * sign(max(0, {ovv[2]} - {ovv[1]}))', LP, ug)
                fz = g.P(f'{rp}fz', f'1 - {fx} - {fy}', LP, ug)
                fk = (fx, fy, fz)
                sgn = [f'sign({o_[k]})' for k in range(3)]
                nR = g.P3(f'{rp}n', tuple(add(*(mul(mul(fk[k], sgn[k]), colR[k][c]) for k in range(3))) for c in range(3)), LP, ug)
                # fx + fy + fz = 1, so write these as base + differences (constant for cubes)
                sel3 = lambda vals: add(f(vals[2]), mul(fx, f(vals[0] - vals[2])), mul(fy, f(vals[1] - vals[2])))
                hn = PE(f'{rp}hn', sel3([hR[k] for k in range(3)]), LP, ug)
                hl1 = PE(f'{rp}h1', sel3([hR[(k + 1) % 3] for k in range(3)]), LP, ug)
                hl2 = PE(f'{rp}h2', sel3([hR[(k + 2) % 3] for k in range(3)]), LP, ug)
                # incident corner local coordinates along (normal, lateral1, lateral2) are affine in the corner signs
                oa = g.P(f'{rp}oa', add(*(mul(mul(fk[k], sgn[k]), o_[k]) for k in range(3))), LP, ug)
                o1 = g.P(f'{rp}m1', add(*(mul(fk[k], o_[(k + 1) % 3]) for k in range(3))), LP, ug)
                o2 = g.P(f'{rp}m2', add(*(mul(fk[k], o_[(k + 2) % 3]) for k in range(3))), LP, ug)
                Am = [g.P(f'{rp}A{m}', add(*(mul(mul(fk[k], sgn[k]), Crow(k, m)) for k in range(3))) + f' * {hI[m]}', LP, ug) for m in range(3)]
                B1 = [g.P(f'{rp}P{m}', add(*(mul(fk[k], Crow((k + 1) % 3, m)) for k in range(3))) + f' * {hI[m]}', LP, ug) for m in range(3)]
                B2 = [g.P(f'{rp}Q{m}', add(*(mul(fk[k], Crow((k + 2) % 3, m)) for k in range(3))) + f' * {hI[m]}', LP, ug) for m in range(3)]
                ax1 = g.P3(f'{rp}e', tuple(add(*(mul(fk[k], colR[(k + 1) % 3][c]) for k in range(3))) for c in range(3)), LP, ug)
                ax2 = g.P3(f'{rp}g', tuple(add(*(mul(fk[k], colR[(k + 2) % 3][c]) for k in range(3))) for c in range(3)), LP, ug)
                refs[Rb] = dict(I=Ib, ovm=ovm, n=nR, hn=hn, hl1=hl1, hl2=hl2, oa=oa, o1=o1, o2=o2, A=Am, B1=B1, B2=B2, rp=rp,
                                ax1=ax1, ax2=ax2, R=Rb)
            # exactly one reference face per pair (ties go to `a`): with lateral clipping either face
            # yields the right patch, so testing both would only double the work
            gr['refsel'] = (refs[a], refs[bb])
            # face-axis SAT early out: separated along any face normal -> no corner tests at all
            ovl = g.P(f'{gid}ov', f"sign(max(0, min({refs[a]['ovm']}, {refs[bb]['ovm']})))", L1, gate, syntax='<integer>')
            useA = g.P(f'{gid}uA', f"{ovl} * (1 - sign(max(0, {refs[a]['ovm']} - {refs[bb]['ovm']})))", L1, gate, syntax='<integer>')
            g.P(f'{gid}uB', f'{ovl} - {useA}', L1, gate, syntax='<integer>')
            for Rb, ug in ((a, f'{gid}uA'), (bb, f'{gid}uB')):
                rf = refs[Rb]
                if PATCHB == 'soft':
                    # (experimental: leaning box piles jitter and never sleep with it)
                    # one contact at the incident box's soft support patch (as for the tray planes), its
                    # centre clamped to the reference face: the deepest incident corner's depth is
                    # hn - oa + sum |A_m|, and each incident axis m moves the patch -sign(A_m) w_m of the way
                    cp = f"{rf['rp']}c0"
                    absA = [f"abs({rf['A'][m]})" for m in range(3)]
                    dm = g.P(cp + 'dm', f"{rf['hn']} - {rf['oa']} + {' + '.join(absA)}", LP, ug)
                    wv = [g.P(cp + f'k{m}', f"-1 * sign({rf['A'][m]}) * min(1, {absA[m]} / max({PATCHC} + {dm} - {absA[m]}, 0.000001))", LP, ug)
                          for m in range(3)]
                    lat1 = add(rf['o1'], *(mul(wv[m], rf['B1'][m]) for m in range(3)))
                    lat2 = add(rf['o2'], *(mul(wv[m], rf['B2'][m]) for m in range(3)))
                    l1c = g.P(cp + 'u', f"clamp(-1 * {rf['hl1']}, {lat1}, {rf['hl1']})", LP, ug)
                    l2c = g.P(cp + 'w', f"clamp(-1 * {rf['hl2']}, {lat2}, {rf['hl2']})", LP, ug)
                    add_contact(cp, rf['I'], Rb, dm, rf['n'], None, '1', LP, ug, prop=False)
                    gr['cd'][-1].update(ref=rf, l1=l1c, l2=l2c, ug=ug)
                    continue
                for j, sg in enumerate(CORN):
                    cp = f"{rf['rp']}c{j}"
                    lin = lambda base, coef: add(base, *(mul(f(s_), cf) for s_, cf in zip(sg, coef)))
                    along = g.P(cp + 'al', lin(rf['oa'], rf['A']), LP, ug)
                    lat1 = lin(rf['o1'], rf['B1'])
                    lat2 = lin(rf['o2'], rf['B2'])
                    dd = f"({rf['hn']} - {along})"
                    # clip the corner laterally to the reference face: for crossed or overhanging boxes
                    # the clipped points are the corners of the real overlap patch
                    l1c = g.P(cp + 'u', f"clamp(-1 * {rf['hl1']}, {lat1}, {rf['hl1']})", LP, ug)
                    l2c = g.P(cp + 'w', f"clamp(-1 * {rf['hl2']}, {lat2}, {rf['hl2']})", LP, ug)
                    act = f"sign(max(0, min({dd}, {along} + {rf['hn']})))"
                    add_contact(cp, rf['I'], Rb, dd, rf['n'], None, act, LP, ug)
                    gr['cd'][-1].update(ref=rf, l1=l1c, l2=l2c, ug=ug)

    # ---- touch flags (LC): the solve runs only for groups with an active contact -------------
    # (a contact's q = act * max(0, depth - moved) needs act = 1, so this is exact, and most
    # broadphase-near pairs are not actually touching)
    for gr in groups:
        if gr['l0touch']:
            gr['tflag'] = gr['flag']
            continue
        gr['tflag'] = f'tc{gr["id"]}'
        if 'refsel' in gr:
            # box/box: no touch flag; the corner tests and the whole solve are declared in both
            # reference-face blocks (as alternatives), so a pair costs 3 blocks instead of 6
            gr['dup'] = (f"{gr['id']}uA", f"{gr['id']}uB")
        else:
            g.P(gr['tflag'], gr.get('touch') or 'sign(' + ' + '.join(cd['act'] for cd in gr['cd']) + ')', L1, gr['flag'], syntax='<integer>')
    for i in range(N):
        g.P(f'tw{i}', 'sign(' + ' + '.join(V(gr['tflag']) for gr in groups if gr['plane'] and gr['a'] == i) + ')',
            L0, AW(i), syntax='<integer>')

    # ---- solve (L2) ------------------------------------------------------------------------
    pair_of = {(gr['a'], gr['b']): gr for gr in groups if not gr['plane']}
    rounds = [[[pair_of[pr]] for pr in rnd] for rnd in SCHED]
    batches = [[[gr for gr in groups if gr['plane'] and gr['a'] == i] for i in range(N)]] + rounds

    # Each batch is its own element in the chain (levels LB, LB+1, ...). A body's running totals
    # (position, rotation, and the position-only "pseudo" shares of both) are inherited '*' props K:
    # a batch that touches the body computes the new totals J (named by batch parity) and the NEXT
    # element aliases K = J. Reading the latest total is then one var() with no fallback chain, and
    # the final state needs no sum over every group the body could have been in.
    NBT = len(batches)
    LFIN = LF = LB + NBT     # final state and writeback (the last batch is read directly, no aliases)
    ACC = ('x', 'y', 'z', 'tx', 'ty', 'tz', 'ex', 'ey', 'ez', 'gx', 'gy', 'gz')
    # a sphere's rotation never enters a contact, so it skips the pseudo share of rotation
    ACCB = {i: ACC if BODIES[i]['k'] == 'box' and os.environ.get('PSEUDOROT', '1') == '1' else ACC[:9] for i in range(N)}
    for i in range(N):
        for c in ACCB[i]:
            g.reg(f'K{i}{c}', syntax='*')
            g.reg(f'JP{i}{c}', syntax='*')
            for par in (0, 1):
                g.reg(f'J{par}{i}{c}')
    has_acc = set()          # bodies that may already have K declared (statically)


    def Kr(i, c):
        init = B[i]['p']['xyz'.index(c)] if c in ('x', 'y', 'z') else '0'
        if c not in ACCB[i]:
            return '0'
        return f'var(--K{i}{c}, {init})' if i in has_acc else init


    def Kfin(i, c):
        """final total: the plane batch's (it is last, so it isn't aliased) or the pairs' latest"""
        return f'var(--JP{i}{c}, {Kr(i, c)})' if c in ACCB[i] else '0'


    def moved(i):
        if i not in has_acc:
            return ('0', '0', '0')
        return tuple(sub(Kr(i, a), B[i]['p'][k]) for k, a in enumerate('xyz'))


    def inv_inertia(i, vec, sname):
        """world-space I^-1 * vec for body i"""
        b = BODIES[i]
        if b['k'] == 'sph':
            return vscale(vec, f(b['ii'][0]))
        col = B[i]['col']
        dk = [g.P(f'{sname}{k}', dot(col[k], vec), L2, curgate) for k in range(3)]
        return tuple(add(*(mul(mul(f(b['ii'][k]), dk[k]), col[k][a]) for k in range(3))) for a in range(3))


    def rot_iso(i, r, t):
        """approx t-direction rotational inverse mass at lever r: mean(I^-1) * |r x t|^2, t unit"""
        b = BODIES[i]
        im = sum(b['ii']) / 3
        return f"{f(im)} * ({dot(r, r)} - pow({dot(r, t)}, 2))"


    def rot_w(i, cvec):
        """c . I^-1 c for a world vector c"""
        b = BODIES[i]
        if b['k'] == 'sph':
            return mul(f(b['ii'][0]), dot(cvec, cvec))
        col = B[i]['col']
        return add(*(mul(f(b['ii'][k]), f'pow({dot(col[k], cvec)}, 2)') for k in range(3)))


    for bi, batch in enumerate(batches):
        L2 = LB + bi
        par = bi % 2
        newacc = []
        for unit in batch:
            contrib = {}
            for gr in unit:
                A_, Bo = gr['a'], gr['b']
                curgate = gate = gr['tflag']
                gp_ = f'b{bi}{gr["id"]}'
                qs = []
                # displacement of each body from earlier batches, read once per group (each read of
                # a version is a var() fallback chain, and every token is re-parsed every pass)
                mA_, mB_ = moved(A_), (moved(Bo) if Bo is not None else ('0', '0', '0'))
                one = len(gr['cd']) == 1     # a single contact reads the displacement once: inline
                # (box/box reads them once per reference block: inline too)
                inl = one or 'ref' in gr['cd'][0]
                dA = P3E(gp_ + 'mA', mA_, L2, gate) if not (inl or all(map(is0, mA_))) else mA_
                dB = P3E(gp_ + 'mB', mB_, L2, gate) if not (inl or all(map(is0, mB_))) else mB_
                dAB = tuple(sub(x, y) for x, y in zip(dA, dB))
                isref = 'ref' in gr['cd'][0]
                rAB = None
                if isref:
                    # box/box: everything that depends on the chosen reference face is declared in that
                    # face's own block (uA / uB) as alternatives of the same names; the touch block
                    # then reads Q, H, D, n, ra, rb without caring which face it was
                    first = True
                    for Rb in (A_, Bo):
                        mine = [(ci, cd) for ci, cd in enumerate(gr['cd']) if cd['ref']['R'] == Rb]
                        rf, ug = mine[0][1]['ref'], mine[0][1]['ug']
                        sgn = 1 if mine[0][1]['a'] == A_ else -1
                        e = dot(dAB, rf['n'])
                        mv = '0' if is0(e) else g.P(f'{gp_}M{Rb}', e if sgn > 0 else f'-1 * ({e})', L2, ug)
                        ql = []
                        for ci, cd in mine:
                            qe = f"max(0, {cd['dd']})" if is0(mv) else f"max(0, {cd['dd']} - {mv})"
                            ql.append((g.P(f'{gp_}q{ci}', f"{cd['act']} * {qe}", L2, ug), cd))
                        D_ = (g.P if first else g.A)
                        kw = {} if not first else {}
                        Qr = D_(gp_ + 'Q', ' + '.join(q for q, _ in ql), L2, ug)
                        Qv = V(gp_ + 'Q')
                        iqr = f'(1 / max({Qv}, 0.000000001))'
                        D_(gp_ + 'H', f'sign({Qv})', L2, ug)
                        D_(gp_ + 'D', '(' + ' + '.join(f'{q} * {q}' for q, _ in ql) + f') * {iqr}', L2, ug)
                        S1 = g.P(f'{gp_}U{Rb}', ' + '.join(f"{q} * {cd['l1']}" for q, cd in ql), L2, ug)
                        S2 = g.P(f'{gp_}W{Rb}', ' + '.join(f"{q} * {cd['l2']}" for q, cd in ql), L2, ug)
                        # patch point relative to the reference body's centre
                        rr = tuple(f"{mul(rf['hn'], rf['n'][c])} + ({S1} * {rf['ax1'][c]} + {S2} * {rf['ax2'][c]}) * {iqr}" for c in range(3))
                        oth = Bo if Rb == A_ else A_
                        ro = tuple(f"{B[Rb]['p'][c]} + {V(gp_ + ('ra' if Rb == A_ else 'rb') + 'xyz'[c])} - {B[oth]['p'][c]}" for c in range(3))
                        ra_e, rb_e = (rr, ro) if Rb == A_ else (ro, rr)
                        for c in range(3):
                            D_(gp_ + 'ra' + 'xyz'[c], ra_e[c], L2, ug)
                            D_(gp_ + 'rb' + 'xyz'[c], rb_e[c], L2, ug)
                            D_(gp_ + 'n' + 'xyz'[c], f"-1 * {rf['n'][c]}" if Rb == A_ else rf['n'][c], L2, ug)
                        first = False
                    Q, has, dbar = V(gp_ + 'Q'), V(gp_ + 'H'), V(gp_ + 'D')
                    n = tuple(V(gp_ + 'n' + c) for c in 'xyz')
                    rAB = (tuple(V(gp_ + 'ra' + c) for c in 'xyz'), tuple(V(gp_ + 'rb' + c) for c in 'xyz'))
                    roff = pb = None
                else:
                    mvcache = {}
                    for ci, cd in enumerate(gr['cd']):
                        n, a_ = cd['n'], cd['a']
                        sgn = 1 if a_ == A_ else -1
                        key = (n, sgn)
                        if key not in mvcache:      # contacts sharing a normal (a box face) share this
                            e = dot(dAB, n)
                            if sgn < 0:
                                e = f'(-1 * {e})'
                            mvcache[key] = e
                        mv = mvcache[key]
                        if is0(mv):     # nothing moved yet (first batch): act * max(0, dd) = max(0, dd)
                            qe = f"max(0, {cd['dd']})"
                        elif cd['act'] == '1':
                            qe = f"max(0, {cd['dd']} - {mv})"
                        else:
                            qe = f"{cd['act']} * max(0, {cd['dd']} - {mv})"
                        qv = PE(f'{gp_}q{ci}', qe, L2, gate)
                        qs.append((qv, cd, '' if a_ == A_ else '-1 * '))
                    single = len(qs) == 1
                    Q = qs[0][0] if single else PE(gp_ + 'Q', ' + '.join(q for q, _, _ in qs), L2, gate)
                    iq = f'(1 / max({Q}, 0.000000001))'
                    has = PE(gp_ + 'H', f'sign({Q})', L2, gate)
                    dbar = Q if single else PE(gp_ + 'D', '(' + ' + '.join(f'{q} * {q}' for q, _, _ in qs) + f') * {iq}', L2, gate)
                    roff = qs[0][1].get('roff') if single else None
                    if roff is not None:
                        pb = None     # the lever arms follow from the contact's offset from its own body
                    elif 'cs' in qs[0][1]:
                        # box on a plane: patch point = p + sum_k h_k col_k (sum_j q_j s_jk) / Q, so the
                        # lever arm is the second term alone
                        if PATCHW == 'depth':
                            Sk = [PE(f'{gp_}S{k}', ' + '.join(mul(f(cd['cs'][k]), q) for q, cd, _ in qs), L2, gate) for k in range(3)]
                            iqw = iq
                        else:
                            # weight the penetrating corners more evenly than by depth: depth weighting
                            # puts the push next to the deepest corner, which over-levels a slightly
                            # tilted box and leaves it rocking every other step
                            wq = [PE(f'{gp_}k{j}', f'sign({q}) * ({PATCHC} + {q})', L2, gate) for j, (q, cd, _) in enumerate(qs)]
                            Sk = [PE(f'{gp_}S{k}', ' + '.join(mul(f(cd['cs'][k]), w_) for w_, (q, cd, _) in zip(wq, qs)), L2, gate) for k in range(3)]
                            iqw = f"(1 / max({PE(gp_ + 'K', ' + '.join(wq), L2, gate)}, 0.000000001))"
                        hb = BODIES[A_]['h']
                        roff = tuple(f"({add(*(mul(mul(f(hb[k]), Sk[k]), B[A_]['col'][k][c]) for k in range(3)))}) * {iqw}" for c in range(3))
                        pb = None
                    else:
                        pb = P3E(gp_ + 'p', tuple('(' + ' + '.join(f'{q} * {cd["pt"][c]}' for q, cd, _ in qs) + f') * {iq}'
                                                   for c in range(3)), L2, gate)
                    if len(qs) == 1 or len({(cd['n'], sg_) for _, cd, sg_ in qs}) == 1:
                        # one contact, or all contacts share one normal (a plane): no averaging needed
                        n = qs[0][1]['n']
                        if qs[0][2]:
                            n = tuple(f'(-1 * {c})' for c in n)
                    else:
                        nb_ = tuple('(' + ' + '.join(f"{s}{q} * {cd['n'][c]}" for q, cd, s in qs) + ')' for c in range(3))
                        nl = PE(gp_ + 'nl', f"max(hypot({', '.join(nb_)}), 0.000000001)", L2, gate)
                        n = P3E(gp_ + 'n', tuple(f'{c} / {nl}' for c in nb_), L2, gate)
                Aa = BODIES[A_]
                if rAB is not None:
                    rA, rB_e = rAB
                elif roff is not None:
                    own = qs[0][1]['a']
                    other = Bo if own == A_ else A_
                    if own == A_:
                        rA = P3E(gp_ + 'ra', roff, L2, gate)
                        rB_e = vsub(tuple(add(x, y) for x, y in zip(B[A_]['p'], roff)), B[Bo]['p']) if Bo is not None else None
                    else:
                        rB_e = roff
                        rA = P3E(gp_ + 'ra', vsub(tuple(add(x, y) for x, y in zip(B[Bo]['p'], roff)), B[A_]['p']), L2, gate)
                else:
                    rA = P3E(gp_ + 'ra', vsub(pb, B[A_]['p']), L2, gate)
                    rB_e = vsub(pb, B[Bo]['p']) if Bo is not None else None
                # a sphere's lever arm to its own surface point along n is parallel to n: no normal
                # torque, and its tangential rotational mass is the constant ii * r^2
                sphA = roff is not None and Aa['k'] == 'sph'
                sphB = roff is not None and Bo is not None and BODIES[Bo]['k'] == 'sph'
                cAn = ('0', '0', '0') if sphA else P3E(gp_ + 'ca', cross(rA, n), L2, gate)
                vA = tuple(add(v, c) for v, c in zip(B[A_]['v'], cross(B[A_]['o'], rA)))
                wA = add(f(Aa['im']), rot_w(A_, cAn))
                if Bo is not None:
                    Bb = BODIES[Bo]
                    rB = rB_e if rAB is not None else P3E(gp_ + 'rb', rB_e, L2, gate)
                    cBn = ('0', '0', '0') if sphB else P3E(gp_ + 'cb', cross(rB, n), L2, gate)
                    vB = tuple(add(v, c) for v, c in zip(B[Bo]['v'], cross(B[Bo]['o'], rB)))
                    vrel = P3E(gp_ + 'vr', vsub(vA, vB), L2, gate)
                    up = f"(-1 * {dot(n, ('0', 'var(--gy)', '0'))} / max(abs(var(--gy)), 1))"
                    # a sleeping partner is frozen this pass, so it acts as immovable (inverse mass 0)
                    sA = PE(gp_ + 'sa', f'(1 - {f(1 - SHOCK)} * max(0, -1 * {up})) * var(--aw{A_})', L2, gate)
                    sB = PE(gp_ + 'sb', f'(1 - {f(1 - SHOCK)} * max(0, {up})) * var(--aw{Bo})', L2, gate)
                    wn = f"({wA}) * {sA} + ({add(f(Bb['im']), rot_w(Bo, cBn))}) * {sB}"
                else:
                    vrel = P3E(gp_ + 'vr', vA, L2, gate)
                    sA = sB = None
                    wn = wA
                wnv = PE(gp_ + 'wn', wn, L2, gate)
                vn = PE(gp_ + 'vn', dot(vrel, n), L2, gate)
                vt = P3E(gp_ + 'vt', tuple(sub(vrel[c], mul(vn, n[c])) for c in range(3)), L2, gate)
                vtl = PE(gp_ + 'tl', f"max(hypot({', '.join(vt)}), 0.000001)", L2, gate)
                # split impulse: lvel cancels this step's approach whenever there is any overlap and
                # carries velocity; the rest pushes out older overlap (beyond the slop, capped) and is
                # removed again from the rederived velocity, so depenetration never launches bodies
                appr = f'max(0, -1 * {vn}) * {h}'
                lvel = PE(gp_ + 'lv', f'max(0, min({dbar}, {appr})) / {wnv}', L2, gate)
                lam = PE(gp_ + 'l', f'max({lvel}, max(0, min({dbar} - {SLOP}, {appr} + {MAXCORR})) / {wnv})', L2, gate)
                lex = PE(gp_ + 'le', f'{lam} - {lvel}', L2, gate)
                bounce = f'{has} * sign(max(0, -1 * {vn} - {BOUNCE_THR}))'
                pn = PE(gp_ + 'pn', f'{lam} + {bounce} * {f(E)} * -1 * {vn} / {wnv} * {h}', L2, gate)
                # friction: effective inverse mass along the sliding direction t (not the normal's:
                # at a box's bottom patch the lever arm is perpendicular to t, ~2.5x more compliant)
                iso_s = lambda b_: f(b_['im'] + b_['ii'][0] * b_['r'] ** 2)
                if not (sphA and (Bo is None or sphB)):
                    tt = P3E(gp_ + 'td', tuple(f'{c} / {vtl}' for c in vt), L2, gate)
                wt = iso_s(Aa) if sphA else add(f(Aa['im']), rot_iso(A_, rA, tt))
                if Bo is not None:
                    wt = f"({wt}) * {sA} + ({iso_s(Bb) if sphB else add(f(Bb['im']), rot_iso(Bo, rB, tt))}) * {sB}"
                wtv = PE(gp_ + 'wt', wt, L2, gate)
                lt = PE(gp_ + 'lt', f'{has} * min({MU} * {pn}, {vtl} * {h} / {wtv}) / {vtl}', L2, gate)
                Pv = P3E(gp_ + 'P', tuple(sub(mul(pn, n[c]), mul(lt, vt[c])) for c in range(3)), L2, gate)
                # torsional friction: one reduced contact point can't resist spin about the normal,
                # so cancel relative spin about n directly, limited by mu * normal impulse * patch radius
                rp_ = min(min(BODIES[x_]['h']) if BODIES[x_]['k'] == 'box' else 2.0 for x_ in (A_, Bo) if x_ is not None) * 0.6
                spin = dot(vsub(B[A_]['o'], B[Bo]['o']) if Bo is not None else B[A_]['o'], n)
                iimA = f(sum(Aa['ii']) / 3)
                wtor = iimA if Bo is None else f"{iimA} * {sA} + {f(sum(BODIES[Bo]['ii']) / 3)} * {sB}"
                lto = PE(gp_ + 'to', f'clamp(-1 * {MU} * {pn} * {f(rp_)}, -1 * ({spin}) * {h} / max({wtor}, 0.000000001), {MU} * {pn} * {f(rp_)})', L2, gate)
                # rolling resistance (a sphere in the contact): cancel relative angular velocity
                # perpendicular to n, limited by ROLL * radius * normal impulse, so balls come to rest
                rl = tuple('0' for _ in range(3))
                # boxes get a smaller arm: it stands in for the support polygon damping the rocking a
                # one-point patch otherwise keeps up (period-2 tilt flips that never let it sleep)
                sph_r = [BODIES[x_]['r'] * ROLL if BODIES[x_]['k'] == 'sph' else min(BODIES[x_]['h']) * ROLLB
                         for x_ in (A_, Bo) if x_ is not None and (BODIES[x_]['k'] == 'sph' or ROLLB > 0)]
                if sph_r and min(sph_r) > 0:
                    wrel = vsub(B[A_]['o'], B[Bo]['o']) if Bo is not None else B[A_]['o']
                    wrt = P3E(gp_ + 'rw', tuple(sub(wrel[k], mul(f'({spin})', n[k])) for k in range(3)), L2, gate)
                    wrl = PE(gp_ + 'rl', f"max(hypot({', '.join(wrt)}), 0.000001)", L2, gate)
                    # cancel at most half the relative spin per contact: every contact reads the same
                    # predicted spin, so a ball touching two things would otherwise flip it each step
                    lr = PE(gp_ + 'rr', f"min({f(min(sph_r))} * {pn}, {wrl} * {f(0.5 * STEP)} / max({wtor}, 0.000000001)) / {wrl}", L2, gate)
                    rl = tuple(f'(-1 * {lr} * {c})' for c in wrt)
                tAe = tuple(add(c, mul(lto, n[k]), rl[k]) for k, c in enumerate(cross(rA, Pv)))
                # spheres use the torque once (isotropic inertia), boxes three times
                tA = tAe if Aa['k'] == 'sph' else P3E(gp_ + 'ta', tAe, L2, gate)
                dthA = inv_inertia(A_, tA, gp_ + 'ia')
                mA = (lambda e: f'{e} * {sA}') if sA else (lambda e: e)
                # the position change is used twice (version, pseudo part): cheaper inline than as props
                dx = tuple('(' + mA(f"{Pv[c]} * {f(Aa['im'])}") + ')' for c in range(3))
                dt = P3E(gp_ + 'qa', tuple(mA(e) for e in dthA), L2, gate)
                # split impulse, cheaply: the position-only share of this group's correction is the
                # fraction lex / pn of what it applied (exact for the normal part); the same share of
                # the rotation must not become spin either (a resting box would rock and never sleep)
                fr = PE(gp_ + 'fr', f'{lex} / max({pn}, 0.000000001)', L2, gate)
                contrib.setdefault(A_, []).append((dx, dt, fr))
                if Bo is not None:
                    tBe = tuple(add(c, mul(lto, n[k]), rl[k]) for k, c in enumerate(cross(rB, Pv)))
                    tB = tBe if Bb['k'] == 'sph' else P3E(gp_ + 'tb', tBe, L2, gate)
                    dthB = inv_inertia(Bo, tB, gp_ + 'ib')
                    dxb = tuple(f"(-1 * {Pv[c]} * {f(Bb['im'])} * {sB})" for c in range(3))
                    dtb = P3E(gp_ + 'qb', tuple(f'-1 * {e} * {sB}' for e in dthB), L2, gate)
                    contrib.setdefault(Bo, []).append((dxb, dtb, fr))
            last = bi == NBT - 1
            for body, cl in contrib.items():
                vgate = unit[0]['tflag'] if len(unit) == 1 else f'tw{body}'
                # the last batch's totals are '*' (left as text for the final to evaluate) and are read
                # there directly, with a fallback to K: no alias, no separate evaluation
                JN = (lambda c: f'JP{body}{c}') if last else (lambda c: f'J{par}{body}{c}')
                vals = {}
                for k, a in enumerate('xyz'):
                    vals[a] = add(Kr(body, a), *(t[0][k] for t in cl))
                    vals['t' + a] = add(Kr(body, 't' + a), *(t[1][k] for t in cl))
                    vals['e' + a] = add(Kr(body, 'e' + a), *(mul(t[2], t[0][k]) for t in cl))
                    vals['g' + a] = add(Kr(body, 'g' + a), *(mul(t[2], t[1][k]) for t in cl))
                for c in ACCB[body]:
                    g.A(JN(c), vals[c], L2, vgate)
                if not last:
                    # box/box has no single touch flag (its solve is duplicated into the two reference-face
                    # blocks); its face-overlap flag covers both
                    agate = f"{unit[0]['id']}ov" if 'dup' in unit[0] else vgate
                    for c in ACCB[body]:
                        g.A(f'K{body}{c}', f'var(--J{par}{body}{c})', L2 + 1, agate)
                newacc.append(body)
        has_acc.update(newacc)

    # box/box solve blocks: duplicate into the two reference-face blocks
    _dup = {gr['tflag']: gr['dup'] for gr in groups if 'dup' in gr}
    _nd = []
    for lev, gate, name, expr in g.decl:
        if isinstance(gate, str) and gate in _dup:
            for ug in _dup[gate]:
                _nd.append((lev, ug, name, expr))
        else:
            _nd.append((lev, gate, name, expr))
    g.decl = _nd
    return SimpleNamespace(NBT=NBT, LF=LF, LFIN=LFIN, Kr=Kr, Kfin=Kfin, moved=moved, has_acc=has_acc)


def final_state(M):
    """each body's final state (LF): position, rotation, velocities; returns {(i, field): expression}"""
    g, AW, B, BODIES, SLEEP_DA, SLEEP_DX, STEP, cur, h = (M.g, M.AW, M.B, M.BODIES, M.SLEEP_DA, M.SLEEP_DX, M.STEP, M.cur, M.h)
    Kfin, LFIN = M.solve.Kfin, M.solve.LFIN
    # final state per body
    L2 = LFIN
    new = {}
    for i, b in enumerate(BODIES):
        d = B[i]
        # the totals are read many times below: evaluate them once
        pos = [g.P(f's{i}{a}', Kfin(i, a), L2, AW(i)) for a in 'xyz']
        if d['q'] is not None:
            th = [g.P(f'th{i}{a}', Kfin(i, 't' + a), L2, AW(i)) for a in 'xyz']
        else:   # sphere: this step's whole rotation (it has no predicted orientation)
            th = [g.P(f'th{i}{a}', f"{f(STEP)} * {o} + {Kfin(i, 't' + a)}", L2, AW(i)) for a, o in zip('xyz', d['o'])]
        # still this step? displacement and rotation below thresholds (velocity is no good: resting
        # boxes carry a bounded phantom velocity from the split impulse)
        # still if this step's motion is tiny, or if it just undoes the previous step's (a resting box
        # can rock back and forth by a hair every other step, which is not motion worth simulating)
        dsx = [sub(pos[k], d['X'][k]) for k in range(3)]
        rot1 = [f'{o} * {h} + {t}' for o, t in zip(d['o'], th)] if d['q'] is not None else th
        vstore = [cur[i]['v' + a] for a in 'xyz']
        lin = f"min(hypot({', '.join(dsx)}), hypot({', '.join(f'{x} + {v} * {h}' for x, v in zip(dsx, vstore))}))"
        ang = f"min(hypot({', '.join(rot1)}), hypot({', '.join(f'{r} + {o} * {h}' for r, o in zip(rot1, d['o']))}))"
        g.P(f'mv{i}', f"sign(max(0, {lin} - {SLEEP_DX}, {ang} - {SLEEP_DA})) + 1 - min(1, abs(var(--GIr) - {i + 1}))", L2, AW(i), syntax='<integer>')
        if d['q'] is not None:
            w_, x_, y_, z_ = d['q']
            tx, ty, tz = th
        else:
            w_, x_, y_, z_ = (cur[i][k] for k in ('qw', 'qx', 'qy', 'qz'))
            tx, ty, tz = th
        qn = (f'{w_} - 0.5 * ({tx} * {x_} + {ty} * {y_} + {tz} * {z_})',
              f'{x_} + 0.5 * ({w_} * {tx} + {ty} * {z_} - {tz} * {y_})',
              f'{y_} + 0.5 * ({w_} * {ty} + {tz} * {x_} - {tx} * {z_})',
              f'{z_} + 0.5 * ({w_} * {tz} + {tx} * {y_} - {ty} * {x_})')
        qr = [g.P(f'sq{i}{k}', e, L2, AW(i)) for k, e in zip('wxyz', qn)]
        ql = g.P(f'sl{i}', f'max(hypot({", ".join(qr)}), 0.000001)', L2, AW(i))
        # canonical sign (qw >= 0) so qw can be rederived from the other three
        cs_ = f"(1 - 2 * sign(max(0, -1 * {qr[0]})))"
        for k, e in zip('wxyz', qr):
            new[(i, 'q' + k)] = f'{cs_} * {e} / {ql}'
        for k, a in enumerate('xyz'):
            new[(i, a)] = pos[k]
            pe = Kfin(i, 'e' + a)
            new[(i, 'v' + a)] = f'({pos[k]} - {d["X"][k]} - {pe}) / {h}'
            pt_ = Kfin(i, 'g' + a)
            new[(i, 'w' + a)] = f'{d["o"][k]} + ({Kfin(i, "t" + a)} - {pt_}) / {h}'

    return new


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
    """#LT's time bank: whether this pass advances time by one step (live), and the clock registers' next values"""
    return (f'--raw:calc(mod(var(--now) - var(--TP) + 100, 100));--avail:calc(min(var(--DB) + var(--raw), 0.05));'
            f'--live:calc(sign(max(0, var(--avail) - {f(STEP * 0.5)})));--consE:calc(var(--live) * {f(STEP)});'
            f'--NTP:var(--now);--NDB:calc(clamp(0, var(--avail) - var(--consE), 0.1));')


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
    """each body's writeback values N* (the registers' next state) and its sleep counter; wake(i), if given, declares
    more NSC alternatives (before reset's, which comes last and wins)"""
    g, N, AW, AS = M.g, M.N, M.AW, M.AS
    for i in range(N):
        for fl in FIELDS:
            if fl == 'qw':
                continue
            # awake & live: the new state; no time budget: hold; asleep: hold pose, zero velocity;
            # reset (checked last, wins): the scene's initial state
            # only the awake & live case is declared: otherwise the register falls back to the
            # current value (universal syntax: undeclared = guaranteed-invalid -> var() fallback).
            # A body about to fall asleep stores zero velocity, so it also wakes from rest.
            ne = new[(i, fl)]
            if fl[0] in 'vw':
                ne = f'var(--zs{i}) * ({ne})'
            g.P(f'N{fl}{i}', ne, LF, AW(i), syntax='*')
            g.A(f'N{fl}{i}', f'var(--i{fl}{i})', LF, ('rst', 1))
        # (the counter is tested against half-integers here and on #LS: it comes back from its register off by ~1e-6,
        # 46 as 45.999999. Chrome's var() rounds that away (6 significant digits); WebKit's keeps it (6 decimal places),
        # and an exact test woke every sleeping body on every pass)
        g.P(f'zs{i}', f'1 - sign(max(0, var(--NSC{i}) - {SLEEP_K + 0.5}))', LF, AW(i))
        sc = V(f'SC{i}')
        # awake: count still passes up to K (ready); a ready body that isn't blocked goes to K+1 (asleep)
        cnt = f'min({SLEEP_K}, {sc} + 1)'   # (only declared on passes that advance time)
        ready = f'sign(max(0, {sc} - {SLEEP_K - 0.5}))'
        # '*': undeclared on passes that don't advance time, so the register keeps its value
        g.P(f'NSC{i}', f'(1 - var(--rst)) * (1 - min(1, var(--mv{i}))) * ({cnt} + {ready} * (1 - var(--bk{i})))', LF, AW(i), syntax='*')
        g.A(f'NSC{i}', f'(1 - min(1, var(--pk{i}) + 1 - min(1, abs(var(--GIr) - {i + 1})))) * {sc}', LF, AS(i))
        if wake:
            wake(i)
        g.A(f'NSC{i}', f'var(--isc{i}, 0)', LF, ('rst', 1))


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
