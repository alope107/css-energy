# cssgraph: design sketch

Status: steps 1 to 6 of section 8 are done. The core library is built and checked against Chrome (how to use it:
[README.md](README.md)). css-physics's solver (`css-physics/src/solver/`) and both generators' own values (gen3d.py,
css-fps's gen.py) are one cssgraph program, from #LS's read-back and #LT's time budget and flags
(`css-physics/src/solver/flags.py`) to the last level; `lower()` lowers it and cssgraph's printer writes the rules.
js-minus-js is next. Sections 4 onward are still a design.

cssgraph is a Python library for writing CSS computations the way JAX or `torch.fx` programs are written. You
write ordinary Python over symbolic values. That builds a dataflow graph, and the graph is lowered to registered
custom properties and gated rules. The same graph can also be evaluated in Python.

The first user would be css-physics's solver (`css-physics/src/rigid3d.py`), which css-fps also runs. Later,
js-minus-js's compiler stages (`compiler/cc_dsl.py`, then on its own `compiler/dsl.py`) could move onto it (now
they have: §8).

## 1. What it fixes

1. **The solver is hard to read.** `rigid3d.py` builds CSS as f-strings: `g.P(f'{gp_}q{ci}', f"{cd['act']} *
   {qe}", L2, ug)`. Each line mixes the physics with where the value lives (level `L2`), when it's computed (gate
   `ug`), what it's called (`gp_ + 'q'`) and how it's spelled. `simp.py` then parses those strings back into trees
   to simplify them.
2. **The behaviour is written down twice.** js-minus-js keeps `machine/csssim.py` as an oracle for
   `machine/gen_css.py` and syncs them by hand. css-physics has no oracle at all: its only test is running the page.
   With one graph and two backends, the oracle comes for free and can't drift.

`compiler/dsl.py` (since folded in as `seq.py` and `ints.py`) already did item 2 for integers: a hash-consed graph, predication (`Ctx.when`), SSA, and both
`run_python` and `css`. cssgraph generalises it. It adds floats, vectors, stages (levels), gates, and values carried
across stages.

## 2. The model

CSS custom properties behave like a dataflow machine with four features. Each one becomes a concept in the
library.

| Concept | In CSS | In cssgraph |
|---|---|---|
| **Value** | a registered property, or text inlined into a declaration | `Expr` of kind number, integer or flag (0 or 1); `Vec3` |
| **Stage** | one element of the chain (a level). A property can't depend on itself on one element, so iterating takes a new element | `with p.stage("narrowphase", "#L1"):` |
| **Gate** | `@container` with an owner name, or a `style()` query, around a rule | `with p.when(flag):` |
| **Carry** | an inherited property that some levels redeclare and the rest pass through (rigid3d's `K`/`J` totals) | `Carry`: `total += dx` inside a stage |

### Semantics (what the Python backend computes)

1. **Python control flow runs at build time.** `for body in bodies:` unrolls, and `if body.is_box:` specialises.
   Data-dependent choices are `where(c, a, b)` or arithmetic on a `Flag`, as with JAX's `lax.cond`.
2. **Reads only go up.** A value may read values from its own stage or earlier ones. A cycle inside a stage is a
   build error.
3. **An undeclared property inherits or resets.** Where no declaration of a property applies on an element, it
   takes the parent's value if it inherits, else its initial value. For a value declared on one stage only, that
   means a gated value is 0 wherever its gate is off, which is what makes adding gated contributions work. A gate
   reads its flag on the parent element. Inlining a value is only exact inside its own stage and gate, so the
   lowering inlines only there (lower.py).
4. **One name defined under several gates becomes one property with several declarations.** Where they differ,
   the gates must exclude each other; the Python backend asserts that at run time, the way `statcheck.py` checks it
   on the page. The same expression under several gates is the union of the gates (a pair's flag, computed if
   either body is awake). The one exception is said out loud: `when(flag, overrides=True)` declarations win where
   they and another apply (a reset over the usual update), and their rules go after the stage's others, so the
   cascade agrees.
5. **Numbers are Chrome's.** The backend does arithmetic in doubles, in the order the printed text implies. These
   are the facts it models, each found or confirmed by `chrome/check.py`, which compares it with Chromium on random
   programs:
   - a `var()` read keeps 6 significant digits (engine/README.md, `var-6-digits`), -0 reads as 0, and the token it
     substitutes is clamped to a float's range;
   - at the top level NaN becomes 0, and an infinite result is stored as a double's maximum (so it reads back as
     3.40282e+38);
   - math functions propagate NaN (`max(0, NaN)` is NaN), and `round(up, ∞)` is ∞;
   - an `<integer>` property rounds halves up, and a bare `var()` or `2.5` is invalid there: every value of 10^6 or
     more serializes with an exponent, which isn't an `<integer>` token. So the printer wraps those in `calc()`;
   - `style(--i: N)` never matches a `calc()`-computed `<integer>` outside 0–255 (bugs/README.md), so gates compare
     with `calc(N)` there.

   - `sin()` and `cos()` of a number convert radians to degrees and use Chromium's own range reduction
     (`gfx::SinCosDegrees`), which differs from libm by up to tens of ulps; the backend ports it.

   A WebKit mode (6 decimal places, css-physics/CLAUDE.md) isn't written yet.

## 3. The API, on a small function

`time_budget` (rigid3d.py:1350) as it is today:

```python
def time_budget(STEP):
    return (f'--raw:calc(mod(var(--now) - var(--TP) + 100, 100));--avail:calc(min(var(--DB) + var(--raw), 0.05));'
            f'--live:calc(sign(max(0, var(--avail) - {f(STEP * 0.5)})));--consE:calc(var(--live) * {f(STEP)});'
            f'--NTP:var(--now);--NDB:calc(clamp(0, var(--avail) - var(--consE), 0.1));')
```

In cssgraph:

```python
def time_budget(p: Program, clock: Clock, step: float) -> Expr:
    """Whether this pass advances the simulation by one step: wall time since the last pass plus banked time,
    capped so a stalled tab doesn't fast-forward."""
    elapsed = p.let("raw", mod(clock.now - clock.last + 100, 100))     # --now wraps at 100 s
    avail = p.let("avail", min_(clock.banked + elapsed, 0.05))
    live = p.let("live", avail > step / 2)
    spent = p.let("consE", live * step)
    clock.write(last=clock.now, banked=clamp(0, avail - spent, 0.1))
    return live
```

- `p.let(name, expr)` names a value. If the value is materialised, it becomes the property `--<scope><name>`. The
  lowering still decides whether to materialise it (section 5), and `keep=True` overrides that.
- A comparison gives a `Flag`: `a > b` lowers to `sign(max(0, a - b))`.
- `clock` is a group of declared inputs and outputs (`p.input`, `p.export`). The registers and readback stay
  hand-written CSS. The graph only knows which properties it reads and writes.

## 4. The contact solve, before and after

This is the core of `contacts()` (rigid3d.py:632–850): one Gauss–Seidel visit of one contact group. Below,
`rigid3d.py:785–808`, with its comments removed:

```python
wnv = PE(gp_ + 'wn', wn, L2, gate)
vn = PE(gp_ + 'vn', dot(vrel, n), L2, gate)
vt = P3E(gp_ + 'vt', tuple(sub(vrel[c], mul(vn, n[c])) for c in range(3)), L2, gate)
vtl = PE(gp_ + 'tl', f"max(hypot({', '.join(vt)}), 0.000001)", L2, gate)
appr = f'max(0, -1 * {vn}) * {h}'
lvel = PE(gp_ + 'lv', f'max(0, min({dbar}, {appr})) / {wnv}', L2, gate)
lam = PE(gp_ + 'l', f'max({lvel}, max(0, min({dbar} - {SLOP}, {appr} + {MAXCORR})) / {wnv})', L2, gate)
lex = PE(gp_ + 'le', f'{lam} - {lvel}', L2, gate)
bounce = f'{has} * sign(max(0, -1 * {vn} - {BOUNCE_THR}))'
pn = PE(gp_ + 'pn', f'{lam} + {bounce} * {f(E)} * -1 * {vn} / {wnv} * {h}', L2, gate)
iso_s = lambda b_: f(b_['im'] + b_['ii'][0] * b_['r'] ** 2)
if not (sphA and (Bo is None or sphB)):
    tt = P3E(gp_ + 'td', tuple(f'{c} / {vtl}' for c in vt), L2, gate)
wt = iso_s(Aa) if sphA else add(f(Aa['im']), rot_iso(A_, rA, tt))
if Bo is not None:
    wt = f"({wt}) * {sA} + ({iso_s(Bb) if sphB else add(f(Bb['im']), rot_iso(Bo, rB, tt))}) * {sB}"
wtv = PE(gp_ + 'wt', wt, L2, gate)
lt = PE(gp_ + 'lt', f'{has} * min({MU} * {pn}, {vtl} * {h} / {wtv}) / {vtl}', L2, gate)
Pv = P3E(gp_ + 'P', tuple(sub(mul(pn, n[c]), mul(lt, vt[c])) for c in range(3)), L2, gate)
```

The whole visit in cssgraph, covering lines 639–850:

```python
def solve_group(p: Program, group: ContactGroup, A: Body, B: Body, k: Constants) -> None:
    """One Gauss–Seidel visit of one contact group: a split impulse along the normal, Coulomb friction along the
    sliding direction, torsional and rolling friction. Adds the result to A's and B's running totals.
    B is WORLD for a plane contact."""
    # Depth now: the narrowphase depth, less how far earlier batches have already moved the bodies apart.
    apart = A.totals.moved - B.totals.moved
    q = [c.active * relu(c.depth - c.side * dot(apart, c.normal)) for c in group.contacts]
    Q = p.let("Q", sum_(q))
    touching = Q > 0
    depth = p.let("D", sum_(qi * qi for qi in q) / max_(Q, 1e-9))     # mean depth, weighted by depth
    n = group.normal(q)
    rA, rB = group.levers(q, A, B)                                   # contact point from each body's centre

    vrel = p.let("vr", A.velocity_at(rA) - B.velocity_at(rB))
    vn = p.let("vn", dot(vrel, n))
    vt = p.let("vt", vrel - vn * n)                                    # sliding velocity
    slide = p.let("tl", max_(norm(vt), 1e-6))

    sA, sB = shock_scale(n, A, B, k)
    wn = p.let("wn", A.inv_mass_along(rA, n) * sA + B.inv_mass_along(rB, n) * sB)

    # Split impulse: lvel cancels this step's approach and becomes velocity. The rest pushes out older overlap
    # beyond the slop, capped, and doesn't become velocity, so pushing bodies apart never launches them.
    approach = relu(-vn) * k.h
    lvel = p.let("lv", relu(min_(depth, approach)) / wn)
    lam = p.let("l", max_(lvel, relu(min_(depth - k.slop, approach + k.max_corr)) / wn))
    pseudo = p.let("le", lam - lvel)
    bounce = touching * (-vn > k.bounce_threshold)
    pn = p.let("pn", lam + bounce * k.restitution * -vn / wn * k.h)

    # Friction uses the sliding direction's own inverse mass, not the normal's: at a box's bottom patch the
    # lever is perpendicular to t, about 2.5x more compliant.
    t = vt / slide
    wt = p.let("wt", A.inv_mass_across(rA, t) * sA + B.inv_mass_across(rB, t) * sB)
    lt = p.let("lt", touching * min_(k.mu * pn, slide * k.h / wt) / slide)
    P = p.let("P", pn * n - lt * vt)

    twist = twist_impulse(n, pn, A, B, sA, sB, k)                   # spin about n: one point can't resist it
    roll = rolling_impulse(n, pn, A, B, sA, sB, k)                  # Vec3, or ZERO3 with no ball involved
    pseudo_share = p.let("fr", pseudo / max_(pn, 1e-9))
    A.push(dx=inline(P * A.inv_mass * sA),
           dtheta=A.world_inv_inertia(cross(rA, P) + twist * n + roll) * sA, pseudo=pseudo_share)
    B.push(dx=inline(-P * B.inv_mass * sB),
           dtheta=-B.world_inv_inertia(cross(rB, P) + twist * n + roll) * sB, pseudo=pseudo_share)
```

It's shorter because the bookkeeping has moved out, but that's not the main gain. The main gains:

- **`WORLD` removes every `if Bo is not None`.** A plane contact's B is a static body: inverse mass 0, velocity 0,
  totals 0, and `push` does nothing. Constant folding deletes its terms, so a plane contact emits what today's
  separate branch emits. `shock_scale` gives `(1, 0)` against `WORLD`.
- **Shape knowledge lives in methods.** `Body.inv_mass_across(r, t)` holds today's `iso_s` / `rot_iso` sphere
  shortcut. `group.levers()` returns a `Lever` that knows when it's along the normal (a ball's own surface point),
  so `cross(r, n)` folds to 0 there. In the Python code, `sphA` / `sphB` stop being flags threaded through 200
  lines.
- **Names, levels and gates are context.** The caller writes:

  ```python
  for i, batch in enumerate(schedule.batches):
      with p.stage(f"batch {i}", f"#L{LB + i}"):
          for group in batch:
              with p.scope(f"b{i}{group.id}"), p.when(group.touching):
                  solve_group(p, group, group.a, group.b, constants)
  ```

  `scope` builds today's names (`b3p0_1Q`), so tools that read PLAIN names keep working.
- **The box/box duplication becomes a loop.** Today `contacts()` declares the box/box solve once, then rewrites
  `g.decl` afterwards to copy it into both reference-face blocks (rigid3d.py:874–883). In cssgraph that's how it's
  written in the first place: one solve per face, under that face's gate. Equal names under exclusive gates become
  alternative declarations (rule 4).

  ```python
  for face in (pair.face_of(A), pair.face_of(B)):
      with p.when(face.in_use):
          solve_group(p, face.contacts, A, B, constants)
  ```

### The running totals

Today, rigid3d.py:851–871: per body, `J{parity}` = `K` + contributions under the batch's gate, then the next level
aliases `K = J`. The last batch writes `JP`, which is read with a fallback. In cssgraph:

```python
@dataclass
class Totals:
    """What the solve has done to a body so far this step. The pseudo shares are the parts that pushed it out of
    overlap, which must not become velocity."""
    x: Carry[Vec3]
    theta: Carry[Vec3]
    pseudo_x: Carry[Vec3]
    pseudo_theta: Carry[Vec3]

    @property
    def moved(self) -> Vec3:
        return self.x.value - self.x.initial

class Body:
    def push(self, dx: Vec3, dtheta: Vec3, pseudo: Num) -> None:
        self.totals.x += dx
        self.totals.theta += dtheta
        self.totals.pseudo_x += pseudo * dx
        self.totals.pseudo_theta += pseudo * dtheta
```

The parity scheme is written once, in the lowering of `Carry`. Its docstring says why it exists: each read is one
`var()` with no fallback chain. It isn't repeated at each place a total is used.

## 5. The compiler

Passes, in order. Each one is a module with its own tests.

1. **Trace.** Values form a hash-consed DAG. Constants fold as nodes are built, so `0 * x` never exists.
2. **Simplify.** `simp.py`'s rules: flatten sums and products, fold, cancel negations. They work on the tree, not on
   strings. Because nodes are hash-consed, `a*b - b*a` cancels, and that is what makes `WORLD` and along-normal
   levers fold away.
3. **Materialise or inline.** Today's rules: constants and aliases inline (`PE`), and values used once inline
   (`inline2`). Overrides are `keep=True` and, not built yet, `inline()`. Later the measured cost model can decide instead
   (re-parsing ~0.3–0.5 µs per token against ~1.3 µs per declaration, `docs/BENCHMARKS.md`). Changing that is an
   A/B-tested change, not part of the port.
4. **Lower gates.** Group the declarations by (stage, gate) into rules, and choose each gate's test: an owner
   container name, `style(--f: 1)`, or `style(--f)` under `BOOLQ`. That's today's `make_rule`, driven by types: a
   `Flag` is 0/1, so the multi-valued-flag check becomes a type check.
5. **Lower carries.** `K`/`J` parity, `syntax: '*'` for the last batch, fallbacks for bodies no batch has touched
   yet.
6. **Register and name.** `@property` rules from types and inheritance. PLAIN builds get scoped names, others
   minified ones (build3d's job today).
7. **Emit** through `csslabel`, with sections from `p.section("Narrowphase")`.

Because the graph exists before any CSS does, the build can report things before Chrome runs: chain depth,
declarations per stage and gate, an estimated cost per pass, and unused values.

## 6. What stays outside

- **Mechanisms that aren't arithmetic.** Layout readback, anchors, `:has()`, the scene radios and rendering stay
  hand-written CSS (ui3d.css, art3d.py). They connect to the graph through declared inputs and outputs.
  View-timeline registers' read-back and write are `readback.py`'s (where the read-back animations sit, their start
  values, the subjects' offsets): the generators call it rather than writing that CSS by hand.
- **Custom ops** have a Python model and a CSS lowering:

  ```python
  @op(python=lambda word, i: float(int(word // 10**i) % 10 != 0))
  def digit_set(word: Num, i: int) -> Flag:
      """Whether decimal digit i of word is nonzero (the wake digests: six bodies per word)."""
      return Flag.raw(f"sign(mod(round(down, {word} / {10**i}), 10))")
  ```

- **`raw(text, reads=..., type=...)`** is an opaque atom for anything else. Its Python model is required, or the
  Python backend refuses to evaluate the program.

## 7. Code standards

The solver grew during exploration, and it reads like it. The library and anything ported onto it should not. In
the code today:

- `contacts()` is 520 lines and opens by unpacking 25 names from `M` (rigid3d.py:368).
- Groups are dicts that gain keys as they go through passes: `cd`, `l0touch`, `tflag`, `touch`, `refsel`, `dup`,
  `roff`, `cs`, `ug`. Which keys a group has depends on which branch ran (rigid3d.py:378, 412, 422, 529, 557).
- There's dead code: `kw = {} if not first else {}` (rigid3d.py:670) and the unused `Qr` (671).
- An `os.environ` switch sits in the middle of the solver (`PSEUDOROT`, rigid3d.py:578).
- A pass rewrites the declaration list afterwards instead of declaring the right thing (`_dup`, rigid3d.py:874).
- Names like `g`, `B`, `C`, `e`, `o`, `gp_`, `D_`, `A_`, `Bo`, `rf`, `ug`.

The rules for new code:

1. **Records are frozen dataclasses with type hints.** `Body`, `Contact`, `ContactGroup`, `Constants`. No dicts
   used as records, and no fields added after construction.
2. **Small units.** A module holds one concern and stays under ~400 lines. A function reads top-down and stays
   under ~60 lines. A function that needs 25 inputs is two functions.
3. **The physics is named as physics.** Use `inv_mass`, `lever`, `normal_impulse`. CSS property names are a
   separate, generated concern, given through `let`/`scope`.
4. **Configuration is a dataclass passed in.** `os.environ` is read only at the entry point (`gen3d.py`,
   `build3d.py`).
5. **Comments say why, in a sentence or two.** What was tried and failed goes in `docs/HISTORY.md`. Measurements
   go in `docs/BENCHMARKS.md`.
6. **No dead code or commented-out variants.** Experiments live on branches.
7. **Tests.** Every module has `unittest` tests (stdlib only, like the rest of css-physics). The Python backend
   lets the physics be tested without a browser, for example: a resting box's totals stay below the slop after N
   steps.

## 8. Migration, and how we know nothing changed

`same-output.sh` (byte-identical output across 18 configurations) is too strict once the spelling changes. Moving
terms, adding parentheses, or writing `sign(max(0, Q))` where today's code writes `sign(Q)` all change bytes
without changing meaning. Three checks instead:

1. **same-meaning** (`css-physics/tools/same-meaning.py A B`, on two `same-output.sh` runs): each declaration is
   identical, has the same canonical expression (commutative operands sorted), or has the same value at 24 random
   points (relative 1e-9). Anything else, a rule or declaration on one side only, a changed rule order or any other
   changed output field is reported. Spelling can differ, meaning can't.
2. **The Python backend against Chrome:** freeze a state, evaluate the graph, compare every property.
   `tools/xcheck.js` already compares every value on every level across engines, and the Python backend becomes one
   more engine.
3. **The usual:** `smoke.sh 16`, css-fps `make smoke`, and `tr.js` A/B (interleaved) for each ported stage.

Order:

1. Core: values, `Vec3`, simplification, emission, the Python backend, unit tests, and the Chrome check. **Done**
   (README.md).
2. Port `time_budget` and `broadphase`. **Done**: same-meaning over all 18 configurations, 0 differ (533
   declarations canonical, 236 evaluated: constants now written at full precision, the step still at rigid3d's
   9 decimals). The digests didn't need a custom op.

Until the last stage is ported, `css-physics/src/solver/bridge.py` connects the two worlds. A ported stage reads the
unported stages' values as cssgraph inputs (their CSS text parsed, `parse.py`), and each declaration it makes goes
straight to rigid3d's `Gen` (through `Program(on_declare=)`), in order. So rigid3d's optimizer and emitter run
unchanged, and so do the unported stages that read the ported ones' properties by name. Each ported stage also gets
Python tests through the backend (`css-physics/src/solver/tests/`, `make test`).
3. Narrowphase, as one function per shape pair: plane–box, plane–sphere, sphere–sphere, sphere–box, box–box.
   **Done** (`css-physics/src/solver/narrowphase.py`): rigid3d's declarations exactly, in order (`p.prop()` names
   the gates declared later). same-meaning: 0 differ in 17 configurations (61,422 declarations canonical); the
   18th, `inl`, runs rigid3d's older text-driven inliner, which inlines 24 more values of the new spelling, and
   SHARE's shared names shift with them: compared with SHARE=0 it is 0 differ, 24 inlined. Python tests cover
   each shape pair (`solver/tests/test_narrowphase.py`).
4. Solve, with `Carry`, `WORLD`, and box/box as a loop. **Done** (`css-physics/src/solver/solve.py`), with two
   changes to the plan. The running totals are a `Totals` class that writes rigid3d's K/J scheme out, not a general
   `Carry` lowering; cssgraph gained what it needs: '*' properties (kind `ANY`), `var_or()` for `var(--x, fallback)`,
   and `when_any()` for one declaration under several gates (box/box's solve under each face's flag, which replaces
   rigid3d's after-the-fact copy of its declarations). `WORLD` isn't used: rigid3d's plane contacts skip shock
   scaling and more, so a static world body would change the output; it can come once output may change. same-meaning
   against the narrowphase commit (with main merged): 0 differ in all 16 configurations, the same token counts.
   Python tests: a ball sinking into the floor is pushed up, two closing balls apart, symmetrically.
5. Final state and writeback. **Done** (`css-physics/src/solver/state.py`), with the predicted orientation and the
   pick ray (`solver/ray.py`), the last string-built stages in rigid3d.py; cssgraph gained overriding gates (the
   reset's register values win over the update's where both apply, as rigid3d's cascade order made them).
   rigid3d's declarations exactly, in order; same-meaning: 0 differ in all 16 configurations. Python tests: a
   falling ball keeps its predicted motion, a still one counts towards sleep, a spun ball turns once, a box's
   orientation stays canonical (w >= 0), a wake flag and a reset win over the update; rays hit spheres and turned
   boxes.
   The smoke test caught what same-meaning didn't: the simplifier had distributed the ray's `1e9 * (1 - hit)`
   into `1e9 - 1e9 * hit`, which beside `hit * t` loses t in Firefox, whose calc() is float32 (the grab pin landed
   off the arena). The simplifier now keeps a constant times any sum with a constant factored, and same-meaning
   also compares values in floats; against main's rigid3d output (before any port) all 15 comparable
   configurations agree in both.
   The string helpers stay: both generators still build their own values with them (step 6).
6. The generators, the lowering and the emitter. **Done.**
   - The generators' own values are cssgraph values: gen3d.py's pointer ray, prediction and grab; all of css-fps's
     engine (eye and aim, walking, holes, platform faces, rims, tractor, rift gun, gravity through portals, the
     crossing, the camera through a portal). The declarations stayed the same, in order; same-meaning: at most
     1.1e-7 relative (STEP was rounded to 9 digits inside products), and atan2(+-0, +-0) in css-fps's roll, which
     its orthonormal camera axes never reach. cssgraph gained atan2(), an overriding gate beside an ungated
     declaration, a cycle check per gate (a box pair's contact point is read one way under each face's flag).
   - `lower()` replaces rigid3d's optimizer (its inliner, inheritance and SHARE), with `share=` for stage-local
     shared names (from #L2). Same page size at 32 bodies. In Chromium, from one state baked into both pages, the
     next state is identical (all registers and N* values but the clock) at 16 and 32 bodies; frozen step cost
     0.88x against a noise floor of 0.93x (30 interleaved rounds, unleased, load ~15): no measurable change.
     `simp.py`, rigid3d's string helpers and the bridge's forwarding into the Gen are gone.
   - The emitter: cssgraph's `rule()` prints the sheet's rules, with rigid3d's `gate_query` (owner-named
     containers, BOOLQ) and `engine_rules()` (each level's rules, then the input overrides by group); the generators
     keep their sections, which the published pages are cut into. The same declarations in the same cascade order
     per level and property as before, without calc() around single tokens. The text round trip is gone: the Gen
     is only the page's registrations (the generators' inputs and page properties, the sheet's) and the level
     count, and solver/bridge.py the model's program with its levels as stages (`stylesheet()` itself isn't used:
     the generators' pages interleave the engine's rules with their own sections).
   - #LS and #LT (`solver/flags.py`): qw from the registers, the sleep and wake flags, the time budget, the per-body
     ac/as/rd flags and the digests' mix/anyrd, and each generator's own (css-physics: the grab's passes; css-fps:
     the rounded registers, the press, the pick, launch and shot passes). #LM and #LW are empty stages, so the
     lowering knows #L0's parent. css-fps's input on #LT too: the keyboard and wheel (QS, the jump buffer, the
     next gun), the arrows' latches, the look and, under `p.media('(pointer: coarse)')` (new in cssgraph: an `@media`
     rule after the stage's others, which wins over the unconditional declaration), the touch pads, buttons and
     follower. Still hand-written: the register animations and their start values, css-fps's portal frames (table
     lookups by if()).
   - css-fps's levels (main, 2026-12-07): the platform slots (sl<s><i> on #LW; the slot faces on #L0, one rule per
     platform, whose gate css-fps prints as a container-name test), portals on blocks' sides, the rift ray's shared
     slabs, the push out of overlapping footprints (two rounds, their bounds by `lookup()`, new: an if() table on an
     integer property kept by name), portal depth and the bodies' shade registers, ported as they merged; in Chromium
     the same next state as main's from one baked state on the lab and rooms levels. Same declarations and registrations
     (values only reordered); in Chromium the same next state from one baked state; `make test` runs the flags.

### js-minus-js

`dsl.py` folds in (its `ite` is `where`; its `Ctx`, a predicated straight-line program, became `seq.Seq`). Its cleanest user is the compiler (`cc_dsl.py`),
which is arithmetic. `gen_css.py` is mostly cache, ports and readers, which are custom ops and raw CSS, so it gains
less. In stages, each keeping L2/L3 and the page's rules as they were:

1. **dsl.py's values are cssgraph expressions.** **Done** (branch jmj-cssgraph, 2026-12-08). The DSL's own node type,
   simplifier, evaluator and printer are gone: its operations are cssgraph's (`equal`, `greater`, `where`, …), it
   prints with `css.value(…, canonical=True)`, and `Ctx.run_python` runs the program through `pyfn.py` (new: the
   program compiled to one Python function, checked against `evaluate.py`). cssgraph gained `equal`/`unequal`,
   integer comparisons as one function, `pyfn`, printing with `ref`/`small`/`canonical`, and constructor memos.
   The page: the same 235 rules, 5.5% less CSS (integer comparisons are shorter); L2 the same 23,359 parser steps,
   479 temps evaluated per step (490). A variant took ~2.5x longer to build (0.17 s, 0.067 s before): the old DSL
   made one node per operation (`==`, `?`), cssgraph lowers each at once into arithmetic (an equality is four nodes,
   a guarded set three). Then a guarded block whose guard is the constant 0 stopped being run (`for _ in
   ctx.when(c)`, a loop that runs once or not at all): 94% of the build was in such blocks (a specialised variant
   reaches a few of the parser's ~30 modes), so a variant takes 11 ms (6x faster than the old DSL) and a cold
   `make page` ~6 s (~24 s). `tools/skipcheck.py` checks skipping changes no value. Lead: high-level nodes lowered
   only when printed.
2. **The predicated context into cssgraph.** **Done** (2026-12-08). `Ctx` (guards, SSA temps, `set` under a guard,
   dce, inline of single-use temps, dead blocks skipped, run through `pyfn`) is `cssgraph/seq.py`'s `Seq`, beside
   `Program`, and the DSL's integer vocabulary (`add eq ite and_ fdiv …` over Python ints) is `cssgraph/ints.py`;
   dsl.py is gone. A `Seq` owns its leaves (`S()`, `I()`, temps), so programs built one after another free each
   other's nodes without the module-level reset the DSL needed. The page and every variant are byte-identical.
   `Seq` makes one element's declarations with branches as guards (`ite` merges); `Program` makes many elements'
   with branches as gates (container queries). css-physics and css-fps branch with gates today; a `Seq` would suit
   a loop unrolled inside one element. Next: a `Seq` as one stage of a `Program` (stage 3).
3. **ccpage5's glue as cssgraph stages.** **Done in part** (2026-12-08): what is general in it, dispatch, is
   `cssgraph/dispatch.py`: specialised `Seq`s, one per key (mode and token code; a character class), each in a rule
   gated on the parent's key properties; their temps pooled (`pool`), identical bodies merged into one rule whose
   condition lists every key served (`Rules`, which refuses a key served twice). ccpage5's parser variants and lexer
   classes use it; the page is byte-identical. Not moved: the chain itself (the levels, their A/B parity, timelines,
   anchors, the token registers). A `Program`'s stages are ordered and acyclic, and a level reads the properties its
   parent level wrote under the other parity's names, a cycle of two stages repeated down the chain; its gates are one
   flag each, the variants' are or-sets over two keys. Moving the chain needs both in `Program` (a stage pair that
   repeats, gates as conditions over key properties); until then the chain's few hand-written declarations stay text.
4. **gen_css.py's instruction arithmetic** in cssgraph, and csssim derived from it where it's arithmetic. **Begun**
   (2026-12-08): `js-minus-js/machine/alu.py` defines operand decoding (`kB aB xB …`, `oaddr`) and the ALU's
   results (`BINE`) as cssgraph expressions; gen_css.py prints them and csssim.py's `ALU` is `pyfn.function` of the
   same expressions, so the page and its model can't drift there (206,580 operand pairs equal to the old lambdas; C1,
   C2, FizzBuzz to HALT 0.995x). Then the value predicates (`isstr` …), user code's comparisons and jumps (fast
   path and condition) and the dynamic operators (`DR`, `DOK`, `DVAL`), their per-opcode tables through the new
   `select` (`if()` with expression branches); csssim runs those too (`dyn_fns`, `jump_fns`, in place of
   cc_ref.dyn_fast), and `js-minus-js/tests/alu_check.py` (make c1) compares every one with cc_ref's on each range's
   edges and the kinds of value crossed. Its first run found a page bug the suite had missed: DDIV didn't check its
   quotient's range, so 262143 / -1 wrote a word that isn't a number (`q + 1` NaN). **The rest of the CPU's
   arithmetic** (branch jmj-cond): the cache's lookups, reads, fills and writes, the fetch, every class (the cat,
   array, object, print, primitive and network ones; `build_class`'s good / hit / ok / first-miss sums), the class
   dispatch, the registers' subjects, the fill stages and the export are values too. That needed `cond` (an `if()`
   whose conditions are `style()` queries combined with and / or / not: the classes test other registers than --op,
   and several at once), `parse.py` reading `if()`, and `same.py` to check the port: every rule of the page's and
   the REPL's cpu.css (and the subjects, which are in the HTML), in the default build and with STAGE=0, STAGE=8,16,
   ICACHE=8,1 and node.css's page, means what it did (a few hundred rules compared by value, the rest the same node
   or the same text). Still text, on purpose: the FPU (Dekker splits and limb arithmetic are error-free transforms
   that a simplifier would break), layout lengths (`px`, `cqw`) and counters.

## 9. Open questions

1. **Names during the port.** Decided: today's names, exactly (tools, BODYINFO and xcheck read them), given by
   every `let`. Scoped automatic names can come in a later, separate change.
2. **Who decides placement and inlining.** Proposal: the author decides at first, as today but declaratively, and
   the compiler checks the semantics rules. Hand decisions over to a cost model only with A/B evidence.
3. **Nested gates.** The plane batch updates a body's totals under "touches any plane" (`tw<i>`), and each plane
   group's solve runs under its own touch flag. Nested `@container` rules cost more than flat ones. Likely answer:
   `when(inner, within=outer)` states the implication, the declarations use the inner gate alone, and the carry
   update uses the outer one.
4. **Build time.** css-physics will be capped at 32 bodies (decided 2026-12-05), so the graph stays at most a
   quarter of a 64-body one. Measure it when broadphase is ported. js-minus-js builds ~1,600 programs per page:
   there each constructor call's cost shows (stage 1 above).
