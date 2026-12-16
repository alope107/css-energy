# cssgraph

Write a CSS computation as Python over symbolic values. cssgraph turns it into registered custom properties and
gated rules, and can also evaluate it in Python the way Chrome would. Why and where it's going: [DESIGN.md](DESIGN.md).

```python
import sys; sys.path.insert(0, 'shared/py')
from cssgraph import Program, clamp, evaluate, min_, mod, stylesheet

p = Program()
now, last, banked = p.input('now'), p.input('TP'), p.input('DB')
with p.stage('budget', '#L0'):
    elapsed = p.let('raw', mod(now - last + 100, 100))
    avail = p.let('avail', min_(banked + elapsed, 0.05))
    live = p.let('live', avail > 0.005)                 # a flag: sign(max(0, avail - 0.005))
    p.export(live, p.let('NDB', clamp(0, avail - live * 0.01, 0.1)))
with p.stage('step', '#L1'), p.when(live):              # a rule under @container style(--live: 1)
    p.export(p.let('x', now * 2))

sheet = p.lower()
css = stylesheet(sheet, 'my/generator.py')              # labelled through csslabel
values = evaluate(sheet, {'now': 3, 'TP': 2.995, 'DB': 0.001})   # {stage: {property: value}}
```

## Concepts

| | |
|---|---|
| `p.input(name)` | a property the graph reads but doesn't compute |
| `p.stage(name, selector)` | the element that declarations go to. A property can't depend on itself on one element, so each step of an iteration is a stage |
| `p.let(name, value)` | declare `--<scope><name>`, return what reads it. A `<number>`, or an `<integer>` for a flag or with `kind=INTEGER` (never inferred: `<integer>`s behave differently in Chrome); `kind=ANY` makes a `'*'` property, which holds tokens and has no value until declared. The lowering may inline it; `keep=True` stops that |
| `p.when(flag, value=1, overrides=False)` | declarations inside apply where `flag` has `value` on the parent element. The flag must come from an earlier stage. `overrides=True`: where they and another declaration of the property (gated or not) both apply, they win (their rules come after the stage's others) |
| `p.scope(prefix)`, `p.section(title)` | name prefixes; csslabel sections |
| `p.media(query)` | declarations inside apply where the media query matches (`'(pointer: coarse)'`), in an `@media` rule after the stage's others, so they win over the property's unconditional declaration there; `evaluate(…, media=)` names the queries that match |
| `p.when_any(*flags)` | each declaration inside is made once under each flag's gate (the same expression, so where several apply they agree) |
| `p.prop(name, kind)` | a property to read or gate on before `let()` declares it (to keep a declaration order); `lower()` checks it gets declared in time |
| `p.export(*props)` | read by hand-written CSS: kept and inherited. Anything nothing exported or kept depends on is dropped |
| `p.lower(share=)` | the sheet; `share(stage)`: the stages whose stage-local, non-inherited properties may share names (`--zn0` …), counted per stage |

Values are `Expr`. Use operators, `max_`, `min_`, `clamp`, `abs_`, `sign`, `mod`, `rem`, `round_`, `hypot`, `sqrt`,
`pow_`, `sin`, `cos` (in radians), `atan2` (the angle as a number of radians), `lookup(x, table)` (`if(style(--x: k): v; …)` on an integer property kept by name), `select(x, cases, default)` (the same with expressions as the branches, tested in the order given; Chrome computes only the branch taken), `tree(digits, table, default, name)` (a big table as a tree of `if()`s whose lower levels are `@function`s: each level costs only the tests it evaluates, so 512 entries cost ~13–15 µs against ~66 µs for a nested `if()` in one declaration; **Chrome only**: Firefox has neither `if()` nor `@function`; `stylesheet()` writes the functions), and `Vec3` with `dot`, `cross`, `norm`. A comparison gives a flag (0 or 1), and so do `equal(a, b)` and `unequal(a, b)` (there is
no `==`: it would break hashing); flags combine with `~ & |` and choose with `where(f, a, b)`. Between integers the
comparisons take one function each (`clamp(0, a - b, 1)`, `1 - min(1, abs(a - b))`). `var_or(prop, fallback)` is `var(--x, fallback)`: the fallback where a `'*'` property has no value. An `Expr` has no truth value, so `if x > y:` raises: choices
that depend on data are `where`, and Python `if`s are for build-time facts.

## Straight-line programs (`Seq`)

A `Program` spreads a computation over elements and branches with gates. A `Seq` is one element's worth: variables
assigned in order, a branch a guarded block whose assignments become `ite` merges, every value a temp (one declaration).

```python
from cssgraph.ints import *              # integer vocabulary: K add sub mul fdiv mod eq ne lt … not_ and_ or_ ite
from cssgraph.seq import Seq, css

s = Seq(state=['n'], inputs=['x'])
for _ in s.when(gt(s.I('x'), 3)):        # a guarded block: run once, or not at all where its guard is the constant 0
    s.set('n', add(s.v('n'), 1))         # n := n + 1 where x > 3
s.dce(keep=()); s.inline(keep=())        # drop what the result doesn't need; temps used once into their users
s.run_python({('S', 'n'): 0, ('I', 'x'): 5})                 # ({'n': 1}, …), through pyfn
css(s.v('n'), lambda role, name: f'var(--{name})')        # 'calc(var(--n) + clamp(0, var(--x) - 3, 1))'
```

A name bound inside a block is unbound after it where the block didn't run: bind a default before the block and read it
only where the block ran (`Seq(..., skip=False)` runs every block, a reference to compare with). js-minus-js's compiler
step is one (`js-minus-js/compiler/cc_dsl.py`, ~1,600 specialised programs).

## Modules

| | |
|---|---|
| `expr.py` | expression nodes, hash-consed and simplified as they're built; the math functions and their Python models |
| `vec.py` | `Vec3` |
| `program.py` | `Program`, `Prop`, `Stage`, `Gate` |
| `seq.py` | `Seq`, a straight-line program with guarded blocks (above); `css(e, ref)` prints a value canonically |
| `dispatch.py` | specialised `Seq`s chosen by container queries: pooled temp names (`pool`), declarations, `Rules` (identical bodies merge, conditions over key properties) |
| `ints.py` | integer arithmetic with Python ints as constants, under short names (`add eq ite and_ fdiv mod …`) |
| `readback.py` | view-timeline registers: read-back animations spread over nested readers (`spread`, `reader_count`, `declarations`: Chrome's per-frame animation work on an element grows with the square of its moving read-backs), their `keyframes`, and the subject's unclamped `offset` |
| `lower.py` | checks, dead-value removal, inlining, inheritance → `Sheet` |
| `css.py` | `calc()` text and labelled stylesheets; `fn_tree(name, digits, leaf, default)` prints a tree lookup with any leaves (numbers, `var()`s, `<custom-ident>`s: js-minus-js's read ports pick anchor names with it) as `@function` rules and the declaration's value, `tree_radices` / `tree_digits` choose and compute the digits (Chrome only, as `tree`); `style_query` is the default gate, and `stylesheet(..., gate_query=)` replaces it. `to_css(e, ref=, canonical=)` / `value(e, syntax, ref=, small=, canonical=)` print one expression: `ref(prop)` names the reads, `canonical` orders integer products by text (for generators that merge identical programs) |
| `pyfn.py` | a straight-line program compiled to one Python function (`compile_fn`), the same values as `evaluate.py`'s model, for running a program millions of times (js-minus-js's L2); `interpret` is the reference, `check=True` runs both; `function(e, params)` makes one expression a Python function of its leaves |
| `readback.py` | view-timeline registers read back: `Readback`s spread over nested reader elements (`spread`, `reader_count`, `declarations`), the write side (`offset`, linear and unclamped), and registers sharing one scroller two to a subject (`pack`, `scroller`, `direct_offset`, `direct_keyframes`) |
| `evaluate.py` | the Python backend; its docstring is the CSS model |
| `parse.py` | calc() text back into expressions (for code that still writes strings, and for comparing builds) |
| `chrome/check.py` | the Python backend against headless Chromium on random programs |

## Building fast, and what it assumes

Nodes are hash-consed (an equal node is the same object) and kept by weak reference, so a program's nodes go when it
does. Each constructor's result is kept on its first non-constant argument (`_memo_call`), so repeating an operation
costs a dictionary lookup; those tables die with their node. Two consequences for generators that build many programs
in one process (js-minus-js builds ~1,600):
- Give each program its own leaves (its own `Prop`s; a `Seq` makes its own). A leaf that outlives its program keeps,
  through its table, everything built on it.
- A product's factors are ordered by node id, which is construction order: stable within a program, not across
  programs built in different orders. Print with `canonical=True` where identical text matters across programs.

## Tests

- `make test-shared` (repo root) runs `tests/`, with no browser.
- `make cssgraph-check` compares about 27,000 values on 400 random sheets with Chrome, tree lookups (`tree`, `fn_tree`) included, in a few seconds. Run it after
  changing `evaluate.py`, `css.py` or the functions, and after a Chrome upgrade. In a worktree without
  `css-physics/node_modules`, set `NODE_PATH=<main checkout>/css-physics/node_modules`.
