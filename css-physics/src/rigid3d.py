#!/usr/bin/env python3
"""The rigid-body solver shared by css-physics (src/gen3d.py) and css-fps (../../css-fps/src/gen.py).

A generator builds a model M (a SimpleNamespace: the Gen g, the bodies, the predicted state B, the current state cur,
the step and the constants each stage names; values as cssgraph expressions or CSS text) and calls the stages in order:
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
  schedule(M)                           the Gauss-Seidel batches' levels
  contacts(M)                           narrowphase, touch flags, the solve: one element per batch (L1, LB ...)
  final_state(M)                        each body's final position, rotation and velocities (LF)
  body_writeback(M, new, LF, …)         the registers' next values and the sleep counters (LF)
  lower_model(M, exports)               the program lowered (returns cssgraph's sheet; engine_rules() writes it)
and the emit and render helpers below. #LS's and #LT's flags above the levels are solver/flags.py's. The stages
are written on cssgraph (src/solver/; the pick ray is
solver/ray.py's ray_cast, which the generators call themselves), as are the generators' own values: one cssgraph
program (../../shared/py/cssgraph/DESIGN.md §8), which lower_model() lowers and engine_rules() writes.
css-physics's docs/ARCHITECTURE.md explains the solver; tools/same-output.sh and tools/same-meaning.py check that a
change leaves both generators' output unchanged.
"""
import math, os, re, sys
from collections import OrderedDict
from types import SimpleNamespace
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
from cssgraph.readback import keyframes, offset     # (the registers' write and read-back)
from solver.settings import THIN


# ---- expression helpers ------------------------------------------------------------
def f(v):
    if isinstance(v, str):
        return v
    s = repr(round(float(v), 9))
    return s[:-2] if s.endswith('.0') else s



class Gen:
    """The page's registered properties (props: name -> (syntax, inherits, initial)) and the engine's number of
    levels."""
    def __init__(self):
        self.props = OrderedDict()
        self.levels = 0

    def reg(self, name, inherits=True, syntax='<number>', init='0'):
        assert name not in self.props, name
        self.props[name] = (syntax, inherits, init)
        return f'var(--{name})'


V = lambda n: f'var(--{n})'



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
        # (a needle about its own axis: no less than 1 / THIN of its largest inertia: solver/settings.py)
        b['I'] = tuple(max(v, max(b['I']) / THIN) for v in b['I'])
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
    return solve(M, M.groups, found)


def final_state(M):
    """each body's final state (LF): position, rotation, velocities; returns {(i, field): value}. Ported to cssgraph:
    solver/state.py"""
    from solver.state import final_state as ported
    return ported(M)


# ---- lowering: the program to a cssgraph sheet ---------------------------------------------------------
def lower_model(M, exports=()):
    """the model's cssgraph program lowered (shared/py/cssgraph/lower.py: dead values dropped, single uses inlined,
    minimal inheritance, shared names for batch-level values: they are stage-local), its registrations put in the Gen
    (with the generator's own) for property_css; exports: names hand-written CSS reads besides the N* registers.
    Returns the sheet, which engine_rules() writes."""
    p = M.bridge.program
    level_props = {d.prop.name for d in p.decls if level_of(d.stage) is not None}     # (#LT's NTP, NDB are its own)
    for name, prop in p.props.items():
        if not prop.is_input and ((name.startswith('N') and name in level_props) or name in exports):
            p.export(prop.leaf)
    sheet = p.lower(share=lambda stage: (level_of(stage) or 0) >= 2)
    g = M.g
    for d in p.decls:
        g.props.pop(d.prop.name, None)
    for r in sheet.registrations:
        if not r.prop.is_input:     # (the generator registered its inputs)
            g.props[r.prop.name] = (r.prop.syntax, r.inherits, '0')
    g.levels = max(g.levels, len(sheet.stages))
    return sheet


def level_of(stage):
    """the Gen level a stage is (#L<n>: stage L<n>), or None for the elements above #L0 (LS, LT, …)"""
    return int(stage.name[1:]) if stage.name[1:].isdigit() else None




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


def register_keyframes(REGS, clock=(0, 100)):
    """the clock (--now's range over its 100 s), and a keyframes rule per register mapping its view timeline onto its value range"""
    return [f'@keyframes clk{{from{{--now:{f(clock[0])}}}to{{--now:{f(clock[1])}}}}}'] + \
        [keyframes(f'q{ri}', rn, f(lo), f(hi)) for ri, (rn, nn, lo, hi) in enumerate(REGS)]


# Named gates: a container query that names a container no ancestor has is rejected almost for free, while an
# ordinary style() query costs ~2.5us per rule per pass whether it matches or not. L0 and L1 carry the container name
# b<i> only while body i is awake or near an awake body, and every rule belonging to body i, or to a pair whose lower
# index is i, names b<i>: the rules of a sleeping neighbourhood cost nothing at all. (Rules at level >= 2 then
# evaluate their gate on L1, which holds every gate value: they are all computed at L0/L1 and inherited.)
OWN_PATTERNS = (r'^np(\d+)_\d+$', r'^tcp(\d+)_\d+$', r'^p(\d+)_\d+(uA|uB|ov)$', r'^nw(\d+)[FCXZ]$', r'^(?:tw|nb|ac|as)(\d+)$')


def gate_query(sheet, ownset='01234', boolq=False, named={}):
    """cssgraph's gate query for the engine's rules: a style query on the flag, in an @container named after the
    flag's owner body (b<i>, OWN_PATTERNS) where it has one, so the rules of a sleeping neighbourhood are skipped
    unevaluated (container_names); boolq: style(--flag) for a 0/1 flag; named: {flag: another container's name}"""
    from cssgraph.css import style_query
    own_rx = [re.compile(p) for i_, p in enumerate(OWN_PATTERNS) if str(i_) in ownset]
    # flags tested against a value other than 0 or 1 somewhere are not 0/1 flags: BOOLQ must not shorten their gates
    multi = {r.gate.prop for r in sheet.rules if r.gate and r.gate.value not in (0, 1)}
    first = {}
    for r in sheet.rules:
        for q, _ in r.decls:
            lev = level_of(r.stage)
            first[q] = min(-1 if lev is None else lev, first.get(q, 1 << 30))     # (above #L0: -1)

    def owner(name):
        for rx in own_rx:
            m = rx.match(name)
            if m:
                return int(m.group(1))
        return None

    def query(gate, stage):
        lev, flag = level_of(stage), gate.prop
        own = owner(flag.name) if lev is not None and lev >= 1 else None
        if own is not None:
            assert first.get(flag, -1) <= 1, flag.name   # (the owner names are on #L0 and #L1's children)
        # style(--flag) is true iff the registered flag differs from its initial 0: the same test as
        # style(--flag: 1) for a 0/1 flag, at about 0.4 us per rule instead of 0.7
        # (only for real 0/1 flags: GIr holds the held body's index + 1, and style(--GIr) for body 0's block was true
        # whenever ANY body was held, so dragging anything also pulled body 0; tools/statcheck.py, grabtest.js)
        if boolq and gate.value == 1 and flag not in multi and flag.initial == 0:
            q = f'style(--{flag.name})'
        else:
            q = style_query(gate, stage)
        return f'b{own} {q}' if own is not None else f'{named[flag.name]} {q}' if flag.name in named else q
    return query


def engine_rules(sheet, query, late):
    """the sheet's rules as CSS: {level (or stage name above #L0): [rule]} in cascade order, and the input overrides, [(group, rule)]: the rules
    gated on a flag named in late (name -> group, a sort key), sorted by group, which the emitter writes after every
    level's rules (each rule matches only its own level, so this keeps each level's cascade order)"""
    from cssgraph.css import rule
    step, overrides = {}, []
    for r in sheet.rules:
        group = late.get(r.gate.prop.name) if r.gate else None
        if group is None:
            lev = level_of(r.stage)
            step.setdefault(r.stage.name if lev is None else lev, []).append(rule(r, query))
        else:
            overrides.append((group, rule(r, query)))
    overrides.sort(key=lambda gr: gr[0])
    return step, overrides


def container_names(N):
    """#L0's names: body i's container name b<i> while it's awake or near an awake body"""
    names = ' '.join(f'var(--A{i})' for i in range(N))
    return '#L0{' + ''.join(f'--A{i}:if(style(--ac{i}: 1): b{i}; style(--nb{i}: 1): b{i}; else: );' for i in range(N)) + f'--AN:q {names}}}'


def name_bodies(rules, N):
    """container_names, cheaper: each name is put into the #L0 rule (rules: changed in place) that has the body's flag for a
    gate already, ac<i> or as<i>, so only a sleeper near an awake body still needs an if(), whose condition Chrome parses anew
    every time (two for a sleeper, one for an awake body: 7% of css-physics's style time). Returns the rule that collects them."""
    for i in range(N):
        for flag, name in (('ac', f'b{i}'), ('as', f'if(style(--nb{i}: 1): b{i}; else: )')):
            at, = (k for k, r in enumerate(rules) if re.match(rf'@container style\(--{flag}{i}(: 1)?\)\{{#L0\{{', r))     # (BOOLQ: without the 1)
            assert rules[at].endswith('}}'), rules[at][-40:]
            rules[at] = f'{rules[at][:-2]};--A{i}:{name}}}}}'
    return '#L0{--AN:q ' + ' '.join(f'var(--A{i},)' for i in range(N)) + '}'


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


def register_css(g, REGS, HS, lbl, cells=None):
    """each register element holds two registers, one per axis (top and left in a scroller HS square): half the
    elements, and an element that moves costs its view timelines about as much as one. The timeline names are
    declared on a nest of small wrappers (.ts > .ts > ...) rather than one ancestor: a restyled element with view
    timelines looks its names up in the scope lists, and short lists made that ~3x cheaper in Chrome 141 (in 153 a
    scope check is a linear scan: the same either way). cells: the registers of each element, (block axis, inline axis or None),
    by default in order. Returns (css lines, number of register elements, number of .ts wrappers)."""
    def rpos(ri):
        rn, nn, lo, hi = REGS[ri]
        src = f'var(--{nn}, var(--{rn}))' if g.props.get(nn, ('',))[0] == '*' else f'var(--{nn})'
        return offset(src, lo, hi, HS, num=f)     # (cssgraph.readback: linear; the read-back's fill mode clamps)
    cells = cells or [(a, a + 1 if a + 1 < len(REGS) else None) for a in range(0, len(REGS), 2)]
    nel = len(cells)
    nts = max(1, -(-nel // 24))
    out = [lbl.section('Registers (#r0, #r1, …)', f'{len(REGS)} registers, two per element: its top and left are the next state, its view timelines read them back'),
           lbl.group('Timeline scopes (.ts wrappers)')]
    for s_ in range(nts):
        out.append(f'#ts{s_}{{timeline-scope:' + ','.join(f'--t{ri}' for cell in cells[s_ * 24:s_ * 24 + 24] for ri in cell if ri is not None) + '}')
    out.append(lbl.group('Register positions'))
    for k, (a, b) in enumerate(cells):
        if b is not None:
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
from solver import orient          # (the registers' orientation)
RF = [('x', 'Rx'), ('y', 'Ry'), ('z', 'Rz')] + list(zip(orient.FIELDS, ('Ri', 'Rj', 'Rk')))   # the pose: register → property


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


def box_faces(i, b, sel):
    """a box's six faces: their size and placement rules and their markup"""
    css, html = [], []
    for fi, (k, sg, tf, wa, ha) in enumerate(FACES):
        wv, hv = 2 * b['h'][wa], 2 * b['h'][ha]
        hx, hy, hz = b['h']
        t = tf.format(hx=f'{f(hx)}px', hy=f'{f(hy)}px', hz=f'{f(hz)}px')
        css.append(f'{sel}b{i} .f{fi}{{width:{f(wv)}px;height:{f(hv)}px;margin:{f(-hv / 2)}px 0 0 {f(-wv / 2)}px;transform:{t}}}')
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
MODEL = ('g', 'BODIES', 'N', 'B', 'cur', 'STEP', 'L0', 'L1', 'MARGIN', 'PLANES', 'WALLS', 'WX', 'WZ', 'MU',
         'E', 'BOUNCE_THR', 'SLOP', 'MAXCORR', 'SHOCK', 'ROLL', 'ROLLB', 'PATCHC', 'STANDS', 'SLEEP_DX', 'SLEEP_DA')


def model(ns):
    """the model the stages read, from a generator's namespace (its globals())"""
    return SimpleNamespace(**{k: ns[k] for k in MODEL})


def register_body_flags(g, N):
    for i in range(N):
        g.reg(f'SC{i}')
        g.reg(f'aw{i}', syntax='<integer>')
        g.reg(f'ac{i}', syntax='<integer>')   # awake and this pass advances time: simulate
        g.reg(f'as{i}', syntax='<integer>')   # asleep and this pass advances time: wake checks only
        g.reg(f'rd{i}', syntax='<integer>')   # ready: still for K passes, awake
        g.reg(f'mf{i}', syntax='<integer>')   # moving: stillness count just reset
        g.reg(f'nr{i}', syntax='<integer>')   # not ready
        g.reg(f'fa{i}', syntax='<integer>')   # fast, while something sleeps


def body_writeback(M, new, LF, FIELDS, SLEEP_K, wake=None):
    """each body's writeback values N* (the registers' next state) and its sleep counter; wake: a flag whose 1 wakes
    every body. Ported to cssgraph: solver/state.py"""
    from solver.state import writeback
    writeback(M, new, LF, FIELDS, SLEEP_K, wake)


def body_registers(N, FIELDS, RANGES, SLEEP_K):
    """the bodies' registers: sleep counters, then each body's state"""
    regs = [(f'SC{i}', f'NSC{i}', 0, SLEEP_K + 4) for i in range(N)]
    for i in range(N):
        for fl in FIELDS:
            lo, hi = RANGES[fl]
            regs.append((f'{fl.upper()}{i}', f'N{fl}{i}', lo, hi))
    return regs
