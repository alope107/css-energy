# Dead ends and open ideas

What was tried and why it lost: check here before proposing an idea. Numbers are from BENCHMARKS.md (mini PC,
Chromium 153) unless marked "141" (an older 2-core VM, Chromium 141). Bugs that shipped are CLAUDE.md gotchas,
guarded by `tools/smoke.sh`.

## Solver and physics

- **Planes solved last:** a stack's floor push never reached the bodies above within the step; phantom downward
  velocities, stacks never slept.
- **Box patches other than today's** (removed knobs `PATCHB=soft`, `PATCHW=even|depth`): a soft box/box patch made
  leaning piles jitter and never sleep; depth-weighted plane corners over-levelled tilted boxes, which rocked every
  other step.
- **The quaternion's vector part as registers** (qx, qy, qz with `qw = sqrt(1 − |q_v|²)`; until 2026-12-22). `var()`'s 6
  digits leave ~1e-3 rad of error near qw = 0, which is every box resting upside down: such boxes jittered and never
  slept. Modified Rodrigues parameters (`src/solver/orient.py`) stay at 1e-6 everywhere for 1–2% more per step (frozen
  32 bodies 1.019, css-fps walking 1.007; interleaved, unleased).
- **Euler angles and the rotation vector as registers:** also 3 values, also cured the upside-down boxes, within 1–4% of
  the quaternion's cost, but need trig to decode (Euler loses precision near its gimbal lock too), with nothing over
  MRP. Every encoding (`ORIENT=quat|euler|rotvec|mrp`), its report and the page that compares them are on branch
  `orient-encodings` (`d941fe8`, an ancestor of main: `css-physics/experiments/orient/REPORT.md`), unmaintained.
- **Pair flags that look ahead** (to wake a sleeper before it is hit, 2026-12-23): right, but the longer test on every
  pair of every step cost 9–11% of a step at 32 bodies awake (`ab.js -r 12`, A/A 0.985). Only the digest words of fast
  bodies look ahead, and only while something sleeps (ARCHITECTURE.md "Sleeping and waking").
- **Velocity-based sleep test:** phantom split-impulse velocity kept resting boxes awake.
- **Sleeping a cluster at once** (Dec 16, `experiments/sleep/README.md`). These were tried to
  make sleep more aggressive or to make a stack sleep together, and all three froze bodies mid-motion. Re-woken from
  their sleep at rest, a box on flip fell 154–160 px and turned 3.1 rad, and rain's bodies moved 6–24 px. Without the
  wakes, nothing re-checks a cluster that has gone to sleep while one of its bodies still tips slowly.
  - Wake hysteresis: a small move restarted the count at 2, so a creeping body woke no neighbour. Rain's wakes fell
    from 14 to 3–5.
  - A global hold: no ready body slept while any ready body was blocked. At the thresholds of the time, rain's one
    rocking box then kept all 32 bodies awake.
  - Blocking at two hops: a body touching a blocked body was blocked too, at one digest more. It fixed css-fps's lab
    stack at raised `SLEEP_DX`, but froze bodies like the others.
  Raising `SLEEP_DX` and `SLEEP_DA` did what was wanted, and the engine kept no code for these.
- **RATE 60 or 45, before the stability fixes:** at 32 bodies RATE 90 was all asleep at 3.5 s; at 60 five bodies never
  slept (and stacks sank), at 45 only 12–20 of 32 slept. 60 works since: "RATE 60" below.
- **Starting every zero-velocity body asleep:** upper layers floated in mid-air. Only bodies on the floor now.
- **Considered, not built:** dynamically bound contact slots (no dynamic indexing: O(N) terms per input per slot,
  ranking O(N²)); Jacobi rounds (per-body sums cost more than the aliases saved; stacks need Gauss–Seidel).

### Stability: boxes creeping off boxes (Dec 22)

Boxes resting on boxes crept 1–3 px/s until they slid off or tipped, and sank into each other at an overhang, since the
first commit; sleep hid it when they fell asleep in time. Found and first fixed on branch `physics-stability`
(October, never merged), then ported to the cssgraph solver and changed (*). Four causes, each enough alone:

- **Phantom spin from position-only rotation.** Depenetration at an off-centre contact turned the box every step without
  counting as velocity; to stay level the box kept the opposite real spin, and rolled along the floor with it.
- **One contact point per box pair:** it had to sit under the upper box's centre of mass, so the box tilted until its
  overhanging corners sank in, and was pushed out sideways along the tilted normal, position-only: no friction.
- **Friction counted as position-only** in the share of the push that was depenetration.
- **Predicted velocities in later batches:** a pair read the lower box still falling after the floor had stopped it, so
  the upper one kept ~20 px/s downward at rest.

What didn't work on the way:

- Rolling resistance for boxes (`ROLLB` 0.3–1): no effect, the creep is in the positions.
- Patch membership in or out: a corner hovering at the limit made the patch jump between one corner and two and shook
  the box. Hence the weight. Only the penetrating corners as the patch: boxes rocked. `PATCH_TOL` 0.5 let one fall.
- `LEVEL` 0 (nothing levels a tilt: stacks keep turning) or 0.7 and up (oscillates).
- The lower box taking a tenth of the upper one's torque, as it does of the push: the floor and the load turned it back
  and forth and it dragged the load. A linear effective mass everywhere: boxes landing on a corner exploded.
- (*) Depenetration that turns the boxes for real, since position-only turning was the first cause: at a corner the turn
  became spin, energy from nothing (6 of 24 random scenes). It moves them only, against their linear mass.
- (*) The tipping torque leaning on the whole push, `push_out` included: a box 2 px past the edge didn't tip.
- (*) The torque solved per patch axis: at a yaw the axes couple, and a remainder of spin stayed. Hence the 2 × 2 solve.
- (*) The pair's patch as a sum over the incident box's 8 corners, solved in world space, with velocities worked out
  from the positions at every contact: stable, but a touching box pair took 1,615 operators against 712 before, and an
  awake step 13–21% longer. The closed form in the face's frame, with running velocities, takes about 700.
- (*) The approach speed read at the patch's middle and the mass at the moved point: a push could add energy.
- (*) No torque for the lower body, always: hit in the air while spinning it was a flywheel that threw the other off,
  and one random collision in six under gravity gained energy, up to doubling it (`tools/invariants.js` had passed 36
  seeds by luck). Fading the whole shock propagation with the approach speed was worse: a landing box drove the one
  below 3–9 px into the floor (14 of 36 drops), and at rest it ran away, a sinking box getting lighter as it sank.
  Fading only the torque, only away from the planes, did it.

Open: slow, nearly flat contacts between boxes can gain a little energy from levelling the tilt (`LEVEL`).

### Bodies pushed into floors and walls (Dec 23)

The planes are solved first, the pairs after them, once each. So what a pair pushes into a plane stays until the next
step: a crate drove a crumb through the floor, and a heavy body a light one into a wall. Found by stepping scenes without a
browser (`tools/lib/sim.js`: hundreds of seeds in minutes; `experiments/lab/lab.js` for one kind of contact at a time).
Overlap with the plane over the steps of a push, 200 random scenes each, median / 90th percentile / worst, px:

| | before | now |
|---|---|---|
| a heavy body thrown at a light one resting on a wall, zero g (`press`) | 7.8 / 21 / 38 | 0 / 5.2 / 8.7 |
| a heavy body dropped on a light one on the floor (`floor`) | 4.5 / 14 / 25 | 0 / 0.1 / 1.9 |
| a crate asleep a little tilted on a crumb: the crumb's top speed, px/s (`squeeze`) | 48 / 144 / 280 | 19 / 58 / 150 |

Of seeds 1–300 of `tools/invariants.js`, 46 scene × check failures became 16: 35 went and 5 came (drop depth 35, 49, 75, 77
and 285, 2.5–13 px for 1–4 steps); energy failures and scenes at rest went from 10 to 1. Two of those were boxes at rest pressed
21 px into the floor for good. What it took:

- **A body's planes solved one after the other** (`Solve.meet_next`, on the same element). Solved from one start and added
  up, a floor's and a wall's push each stopped the same turn: one corner hit in ten gained energy, up to 3.5 times.
- **A plane takes what a pair's push has into it** (`Solve.pressed`): the pushed body counts as immovable along that axis,
  as free as ever along the plane. It counted as `SHOCK` (a tenth) as light only when straight below the other one, and
  against a wall not even that.
- **Within the friction cone it holds along the plane too** (`SLIDES`, `STICKS`). Without that a crumb under a sleeping
  crate, pushed all but straight down, had next to no way to give; the push grew without limit, and in the tower scene one
  left at 7071 px/s (Firefox's smoke test found it; `squeeze` shows it: 483 px/s).

What didn't do it:

- `SHOCK` for every plane, as on the floor (branch `physics-depth`): `press` 2.4 / 8.3 / 18, and a stack's top box could move
  120 px. A tenth of a heavy body's push is still a lot for a light one: in the ratio of the two masses instead of the
  lighter one's, `floor` went only from 4.5 to 1.5 (its median): the normals are tilted.
- Holding a body whatever it was doing: one on its way off the wall, or sliding along it toward the other, was a piston
  that couldn't be stopped, and gave up to 27% of the scene's energy. It counts as held only for what is left of the push
  once it has been stopped. For the same reason the cone holds it against the push, never against friction: a box
  dragged along by one that slid down a wall more than doubled its energy (seed 259: 990 → 2300).
- No torque on a body pushed into a wall, as on the floor: a flywheel. It first gives up the spin that closes the contact.
  The same on the floor let one squeezed body in ten sink over 1.5 px (one in 200 without).
- The torque rule for bodies below the other one only: `press` over 1.5 px in 72% of the scenes, not 33%.
- Solving the planes again after the pairs (earlier): it took the pairs' answer apart.

**What a body didn't move by isn't speed** (`state.py`, `KEEPS`). Held by two contacts that face each other, a body keeps the
push of the one solved last as velocity, and the push-out takes the way back every step. A cube leaning on a ledge and a
wall in css-fps had 8 px/s of it; friction was spent on that, so it crept along both at 3 px/s for good and never slept.
Now the speed shrinks to what the body moved by. Stacks sit better too (`stack`: overlap 0.5 / 1.3 / 1.6 → 0.4 / 0.7 / 0.9 px,
the top box moves 1.1 px, not 1.3), and half the boxes left leaning on another's edge are still leaning 8 s later; before,
all of them had slid flat. It is on in css-fps only (`gen.py` `M.KEEPS`). css-physics has no ledges, it is 1% (16 bodies) to 5%
(32) of a step there, and the talk's triangle, whose start was picked for the solver (`talk.py` `SEED`), stood worse (a square 39 px
off, not 34). No other start of 1600 was found: five stood in `lib/sim.js`, and none of the four tried in Chrome did. They still
creep if kept awake, 1.5 px/s at the median and 6.6 at the 90th percentile: one pass in a fixed order can't balance two contacts.

Left: that creep (asleep, they stay); the overlaps of the seeds above, a hard hit seen a step late; a brick held against a wall
by css-fps's tractor shakes (not looked at; branch `rate30-preview` changes the drag's spring for 30 steps a second only). A
plank wedged between a box, the floor and a wall doesn't bounce in `lab.js wedge`, before or after: that report has no scene yet.

### Needles, crumbs and sheets (Dec 23)

`experiments/odd/` drops bodies the pages don't have: needles, sheets, crumbs, heavy crates (`SIM=1 node
experiments/odd/stress.js`, 12 drops).

- **Needles** spun faster and faster about their long axis and never slept: the inertia about it is 1/50 to 1/600 of the other
  two, and one solve a step can't follow a turn past half a round. 34% of needles thrown at a floor gained energy, up to
  10⁷ times. Now no inertia is under 1/25 of the body's largest (`settings.py` `THIN`, in `mass_props`): none does, all
  sleep, and it costs nothing, since it is worked out in the build. Energy was right in 1 of the 12 drops, now in all; a
  needle's deepest overlap went from 71 px to 6.5 for a step. The pages' own shapes are under 1/14 and don't change.
  Capping the spin's length instead (it fixed 7 of 8) costs a `hypot()` and a division per box and step, and capping it per
  axis turns the axis: worse. The registers' ends (150 rad/s an axis) are such a cap, and still there.
- **Crumbs** under a heavy body: the section above. A marble and a chip that were stuck in the floor for 7 s are out of it.
- **Thin bodies pass through each other** from about 450 px/s: a step is 7.5 px then, the sheet 4. Left: 3 crossings in 3 of
  the 12 drops (11 in 5 before). It takes a swept test per pair, which every pair would pay for in every step ("Pair flags
  that look ahead", above: 9–11%).
- In 5 of the 12 drops something is still awake at the end, creeping at under 1.5 px/s (it was up to 304).

### Boxes sliding off two supports (Dec 23)

A box resting on two others, dead centre and still, slid 2 px before it slept and 8.5 px in 1.5 s (speeding up) if kept
awake; dropped on them it got a kick of 12–38 px/s (from 20–350 px up). Swap the supports' indices and it went the other
way, to the last digit. The support solved first takes the whole load, off the box's centre, and so turns it; the second
turns it back. But the second's friction read that turn as sliding and braked it, and the turn was then cancelled anyway: the sideways push stayed.
Friction now reads the spin the step began with. In a 2D model of the solver (it matched the engine's steps to 3 decimals),
random boxes at rest on two supports slid 9.0 px in 1.5 s before and 0.2 after, and swapping the supports of a random
drop moved where it ended by 16.6 px before and 9.4 after (means of 400).

What didn't do it:

- More iterations: the same step solved up to 10 times over slid as far (8.0 px). It isn't convergence.
- Bottom-up order: the same slide, it only picks the side.
- The second support's push at the end of its patch that comes down (where one push would stop both the fall and the
  turn) instead of nearest the centre: right on paper, 10.2 px by itself; with the fix no better than the fix alone.
- Friction on the spin after the push: 3.6 px left at rest, and harder kicks on landing.
- Counting the turn earlier contacts gave as depth: with the fix, a 100 px drop's kick went from 34 to 26 px/s, and it still
  ended as far off. Not worth its operators.

It costs nothing measurable: 32 bodies stepped from the same states, new against old 1.00 (rain) and 1.01 (stack), the old
page against itself 1.01 in both. Dropped triangles of squares don't stand more often, if anything less (in the model 44 of
200 random starts, 60 before): they land at 1000 px/s on tilted corners, and a reference solver at 960 steps a second with 30
iterations topples nearly all of them.

### RATE 60 (Dec 22)

The default step went from 1/90 to 1/60 s, as in css-fps. What it took:

- The stability fixes above. Before them piles didn't settle at 60; with them all 32 bodies sleep in every scene.
- The sleep limits as times and speeds instead of steps: `SLEEP_K` 30, `SLEEP_DX` and `SLEEP_DA` × 1.5.
- `MAXCORR` × 1.5, the same 90 px/s of push-out. Left at 1 px a step, a body squeezed against a wall stayed in it too long.
- **Stacks of 4 and more sank** (user report). The pair rounds go through the bodies by index, and for neighbours in index
  (box 1 on box 0, 2 on 1, …) from the top down. A box solved before the one under it had been lifted saw that one fall as
  itself: no push. It kept the step's fall as speed and sat a step's fall (g h²: 0.44 px at 60, 0.20 at 90) deeper, and each
  layer added its speed to the next one's. Six boxes stacked in index order, kept awake: 0.4, 0.3, 0.9, 1.5, 16.5 and
  23.5 px of overlap from the floor up at 60, up to 1.25 px at 90, and 21.6 px at 90 once another box landed on them.
  `STANDS`: a body with no vertical speed, or that didn't move last step (its sleep count), is held by something, so what
  lies on it rests on where it will be. No register, no pass more: 0.35 px a layer at 60 in any order (the slop is 0.3).
  By vertical speed alone the worst order still reached 1.5 px: a body that kept some of its fall looked unheld.
  css-fps, live at 60 with the same solver, had it too: its lab's four boxes stacked in index order overlapped by up to
  16.2 px, now 0.35. Both generators' settings then moved to one file (`solver/settings.py`): they had been copies, and
  `MAXCORR` had already been scaled to the step in one and not in the other.
- A step due at 3/4 of one banked, not half: at 60, half a step is exactly a 120 Hz frame, so steps came at random.

What it costs: hits go 1.5× as deep before the solver answers. Of invariant seeds 1–40, 8 scenes break a depth limit (5 since "Boxes sliding off two supports")
(with `STANDS` too) against 3 at 90. Seed 3 is among them and in `make invariants` (seeds 1–8): accepted as a known limit (the user, Dec 22:
a few pixels for a few steps), up to 6 px and 3 steps (`KNOWN` in tools/invariants.js). In seed 3 two boxes
fall together at 650 px/s, the lower one lands, and its edge spins into the upper one within that step: 5 px, two steps.
It takes a second step because the solver has no edge–edge contact: it answers an edge hit with a face patch, at the
patch's middle, where the boxes close more slowly than at the edge. 90 has the same gap and hits it less often.

Holding a body and pulling a box out from under a stack behave as at 90 (16-body stack and tower, stepped): a box held by
its centre is still, by a corner it swings, and what it carried wakes within two steps.

## Style engine mechanics

- **Unnamed `@container style()` gates:** each rule evaluates its style() every pass, matching or not (0.8 µs; 2.5–3.5
  in 141), which dominated sparse scenes. Replaced by owner-named containers.
- **Owner names only on low levels** (`OWNLEV=1`, removed: unnamed rules at the round levels, to dodge the absent-name
  walk): 27 against 22 ms per pass in a 64-body one-body drag. Names on L0/L1 only also didn't re-match deeper down in
  141 (not reproduced in 153).
- **`@function`:** about 2–3× slower than the same math inline (141).
- **`if()` selection inside hot properties:** 4.2 against 2 µs for calc in 141, but 2.70 against 2.61 µs in 153
  (BENCHMARKS §2): re-check before relying on it.
- **Anchor-positioned registers** (state read through anchor positioning instead of view timelines): about 5 ms of
  layout per frame (141).
- **`:has(:nth-child(k):hover)` pointer:** about 30 ms per mouse move; replaced by `anchor-name` on the hovered cell.
- **Explicit inheritance of #LS's children** plus a live toggle on #LS: idle cost 15 ms (141). Fixed by the #LT split,
  the plain wrapper and `.rz`.
- **Compositor interpolation of body poses** (`transition: transform` so the compositor glides at 60 fps): restarts
  begin at the pose's base value, not the animated one, so bodies jump back and forth (`transcheck.js`: 677 of 935
  restarts more than 2 px off; `filmstrip.js`: 122 snap-back cells per 1000 against 1.5), and each restart costs ∝
  the page's registered properties (≈0.05 µs each; at 48 bodies 144 against 53 ms per pass). Doesn't fire on `.bw` at
  all. Screenshots and draw counts looked perfect; only frame-by-frame checks showed it.
- **Inlining more:** `INL_ONLY1=0` (multi-use props) 4% fewer props at 48 bodies, step unchanged (0.991 vs A/A 1.020);
  raising the cost model's threshold (7–13% fewer props) made the step 15–18% *slower*, although a one-temp
  microbenchmark says inlining pays up to ~5 consumers.
- **Hiding the page until its sheets are in** (Dec 23: `display: none` on the body from the head, undone by the last sheet), so that Chrome doesn't lay
  out the bare markup first: 1.06 (IQR 1.01–1.07) of the time to the first frame on 4G (same page twice 1.00), 1.00 (0.87–1.20) with the
  CPU 4× slower (0.94). What takes long is the first style and layout pass of the engine's levels (`../../deploy/README.md`).
- **Inherited custom properties copied per level:** rejected. Inherited and non-inherited cost the same over 50
  levels; 6,000 declared at level 1 cost 7.0–7.4 ms at 8, 66 and 130 levels deep. An empty level costs ~11 µs a pass.

### The frame's second pass (Dec 23)

What works: ARCHITECTURE.md "The lock". Per frame, against the page before it (`tools/framecost.js`; the page against itself
0.98–1.02), with other sessions' work alongside:

- **One lock over all the registers, without a group per body:** 0.63 / 0.73 while everything falls (13–16 awake), where
  a group per body has 0.65 / 0.71, but 0.70 / 0.73 / 0.57 as the tower comes to rest (9, then 1–3 awake) against
  0.66 / 0.68 / 0.45: each step restyled the sleepers' cells too. Groups of 2 bodies: 0.64 / 0.71 and 0.66 / 0.70 / 0.48; of
  4: 0.65 / 0.72 and 0.70 / 0.67 / 0.50. A hidden group costs next to nothing, so the smallest won.
- **The lock without `#LW`'s containment:** the 5,400 boxes above it were looked at twice a frame, 0.8 ms of layout.
- **The hold's gates by the pointer** (`--att`) instead of the register: a held body lost the extra damping of its spin on the step
  it was let go. `samestep.js` found it; no other check did.
- **Fewer or more readers**, once `#LS` ran no animation: 3 at 16 bodies 0.98 / 1.01 / 1.02 / 0.98 of what they were with `#LS` as the
  last of them, 2 0.93 / 0.99 / 1.01 / 0.96, 1 0.97 / 1.00 / 1.02 / 0.95. 2, since the square of the animations on one element is still there.
- **`<span>` register elements** for `<i>` (one rule of the browser's own sheet less each) 0.99 / 1.01, **`container-name: inherit`**
  on the levels for `var(--AN)` 1.00 / 1.05, both 1.00 / 1.01: nothing.
- **A wrapper round a ball's disc,** so that it isn't restyled when only the rings turn: Chrome then sorts the planes that cross
  inside a ball another way, and thousands of pixels changed.

## Spatial partitioning and broadphase

- **Spatial cells** (`CELLS=1`, removed; `83d4fde` has it): awake bodies mark floor cells, a sleeper is present only
  in a marked cell. Correct but slower: one-body drag through 64 sleepers 22.4 against 16.2 ms per pass, 96 with 4
  awake ~60 against 35 ms. The sleepers' bookkeeping (a digit extraction each) costs more than the near tests saved;
  the digest charges only awake bodies.
- **World-AABB broadphase:** keeps 108 of 118 sphere-near pairs at 64 bodies; piles are full of close pairs.
- **Range style queries as the broadphase:** 1.7–2.3 µs per rule, more than the `hypot` flag per axis.
- **Per-body readback elements:** no gain (3.1 against 2.5–2.6 ms at 420 registers); unchanged timelines aren't
  re-sampled.
- **Per-pair container names** (N²/2 idents per level), K rules per pair under per-cell names, `content-visibility` or
  `display: none` per pair (rules must inherit into the chain): not built.

## Firefox and Safari

- **Container names from rules on a wrapper `#LN`** (portable instead of `if()`): every gate on #L0 had to become
  inherited; Chrome +6% (frozen 48). Replaced by a Firefox-only block.
- **Moving Firefox's #LM clock into padding** to keep its box still: stopped the re-match.
- **Shrinking boxes 2–4%** so resting faces don't intersect: Firefox still draws whole bodies in document order.
- **A second step per frame** in Firefox or WebKit: both sample view timelines once per frame (0.97–0.99 steps). (Firefox does
  run two passes in a frame longer than a step, on one time. #LM's clock followed the time alone, so the second kept the
  first one's gates and missed what began to touch in it: `talk-check`'s contacts came late, by up to four steps of a
  60 Hz screen under load, and its triangle fell. Its height follows the time bank `DB` now, which every step spends.
  Found by stepping: from one state both browsers go the same way within 0.04 px for 330 steps, so it wasn't the solver.)
- **The talk's page after going back to 2D, in Firefox:** the pointer was dead (each step's grid has a marker of its own,
  and both had the same view-timeline names: `../../bugs/firefox-timeline-hidden-shadows.html`; now each has its own), and
  if everything slept the squares stayed where they lay: they wait asleep, so the reset woke nobody and #LM's clock, which
  has the gates re-matched, stood still. It runs during a reset too now.
- **Registering `SC` and `GYP` as `<integer>`** so registers read back exact: WebKit doesn't round an animated
  `<integer>` ([327925](https://bugs.webkit.org/show_bug.cgi?id=327925)). Margins of 0.5 instead.
- **Pencil's filter on `.view` reaching the scene in Safari:** `overflow: hidden`, `contain: paint`, `isolation`,
  `will-change`, `clip-path: inset(0)`: no effect (`../../bugs/webkit-reference-filter-composited.html`). The filter
  on every plane, bodies included, refilters moving faces every frame: 62 → ~30 fps at 16 bodies. Scenery only now.

- **The mouse in WebKit** (`:hover` stands still while a button is down, ARCHITECTURE.md §7), before the slider of
  `src/webkit_mouse.py`:
  - **The touch sensor as it is**, with Blink's packing (u = 4096 y + x / 2, y made whole by the box's place): WebKit takes a point
    through all transforms in one matrix and keeps y's fraction, which came out as 4096 px of x for each px. Hence 1/64 px of y as
    the unit.
  - **The slider in no scroller of its own:** the view timeline subtracts 33 million px in 32-bit floats, and x was off by up to
    29 px (standard deviation 11 to 14). In a scroller 4096 px wide, thumb included, up to 5.6 (2). `direction: rtl` on the
    track, to put its exact end at the arena's middle, was slow and read wrong.
  - **`#fg0:active` as "the button is down"**, where Chrome's grid has `.gr:active`: gone 200 ms after the press in Safari 26.2
    to 27.3 ([334059](https://bugs.webkit.org/show_bug.cgi?id=334059)), so a body held still was dropped.
  - `tools/overlaycheck.js` had passed all along: with no hovered cell the ring's distance was NaN, and `NaN > 3` is false.

## Touch

Read from the Chromium source (`ui/events/gesture_detection`) and tested with CDP touch and the Android emulator. What works
now: ARCHITECTURE.md "Touch".

- **A scroller on every body as its handle** (2026-10 to 2026-12-23; `git show 8423020:css-physics/docs/ARCHITECTURE.md`): a
  scroll follows the finger, and the scroller that scrolls names the body. It worked, but a scroll is one gesture for all
  fingers, so one body at a time; it starts at the touch slop, so a still finger held nothing and the body trailed the
  finger by 15 px (a sphere by 28); it held a body by its middle only; a fling had to be stopped before the body was let go.
  Its parts that failed on the way:
  - The dragged scroller snapping itself back: Chrome's end-of-gesture snap is animated (200–500 ms) and part of the
    gesture: the body was pulled back along the drag.
  - A held-time snap area exactly at the offset: a frame behind at release (Chrome animated a sub-pixel snap for 250 ms).
  - A grid of small scrollers as touch tiles: over 1,000 scrollers at phone size.
- **`:active`/`:hover` as the press:** set only by show-press (100–150 ms still), `:active` cleared at the slop. A quick
  drag gets neither. A range slider's `:active` is never set for touch.
- **`scroll-state(snapped)` as the press:** follows the would-snap target mid-gesture.
- **A second sensor over the first while its class says it's in use:** a class comes a frame late, so of two fingers that land in
  one frame both took the first (120 of 150). An anchor on the slider's thumb knows at once: Chrome lays out between them.
- **The cover over the last sensor while only that one is in use:** with the first finger lifted and the second still down, the
  first found the cover. A layer needs every sensor under it to be in use.
- **Two fingers' springs added** on one body: twice the stiffness is unstable at 60 steps/s. Their mean.
- **A feature query for the browsers it doesn't work in:** none says what a slider does with a finger. A slider at rest reads as a
  place no finger can be, and that is the test.

## Art styles

- **Scoping with `:root:has(#a-NAME:checked)`:** an unanchored `:has()` searches the whole subtree once per pass per
  style: +11–18% per pass. Now `#app:has(> #a-NAME:checked)`: ±0.
- **Specular as pow(n·h, p) in a lighting filter:** 8-bit filter steps × the power's slope make a grid of steps across
  highlights; a gradient half vector likewise (Skia dithers). Now a product of per-channel Gaussians of n − h.
- **`k4` in `feComposite arithmetic` for an offset:** k1–k4 apply to alpha too; alpha 0.5 un-premultiplied the colours.
- **Glass** (`backdrop-filter: url()` refraction on every face and disc): 8 fps in software compositing at 16 bodies,
  "hella slow" by hand. Dropped (svg-shading branch, 9e19514). Its displacement scale ignores `objectBoundingBox` in a
  backdrop filter.
- **Normal-mapped materials** (a per-pixel lighting filter per face with the texture's normal map): 0.24 of original's
  fps in software compositing, 0.38 on SwiftShader, against 0.79 / 0.81 lit per face in CSS. Dropped (eef8fa5).
- **Balls as faceted spheres** (8 × 12 textured facets): ~0.24 ms per composited facet per frame, 2 fps at 16 bodies.
  A masked cube of 6 faces per ball costs nothing measurable.
- **A spotlight filter on a floor that never changes:** refiltered every frame in software compositing (30% of fps).
  Baked into two images (`fx3d.spot_floor_maps`, 532cc30).
- **Pixel art in user-space filter units:** WebKit draws nothing (bug 323497, `../../bugs/README.md`).
- **Styles dropped for looks or cost:** paper, studio and materials (2026-12-22/23, trimmed by the user; in software
  compositing studio's per-pixel lighting filter on every face and disc ran at 0.28 of original's fps, materials'
  CSS-lit textures and projected shadows at 0.79; both are in 532cc30's art3d.py and fx3d.py), cel, baroque, Mondrian, crate (trimmed by the user); wireframe, undulating,
  impressionist (colour flecks read as confetti), oil (brush stripes read as cardboard), plasma, pixel (f22b31f).
  Wireframe, plasma, pixel and oil cost most frame rate in software compositing.

## Alternative compute substrates

- **Variable-font metrics** (`1ch`/`1ex` read HVAR/MVAR exactly at style time): each new set of axis values is a new
  font instance (47 µs at 8 axes, 106 µs at 64 axes with 200 regions), 4 outputs, 14-bit inputs; a rotation matrix
  cost ~105 µs in a font against 36 µs in CSS (141).
- **GSUB shaping as arithmetic:** ~25 ns per glyph per lookup, but dozens of lookups per multiply. Break-even at best.
- **avar2** (Chrome 148+): neither the per-instance cost nor the input precision improves.
- **Paused animations as evaluators:** ~128 µs per element against 9–13 µs for calc.
- **`var(ident(…))` dynamic indexing:** unsupported in 153 (`make engine-check`, probe `var-ident`).
- **Iframes for parallelism:** only cross-site iframes get their own process (two at 26 passes/s each), and a
  single-origin artifact can't use them; the iframe's size is a channel parent → child. Untried: SVG `<object>`
  children report their natural size every frame, across processes (`../../survey/chromium/` ch. 01).
- **Newer Chrome:** 153 is only about 10–15% cheaper per property than 141.

## Open ideas, not yet tried

- **The picture of a slow frame's first pass:** at 30 fps and below both passes of a frame step, and the lock saves nothing
  (BENCHMARKS.md "A frame, pass by pass"), but the first one still styles every moving body, for a picture nobody sees.
  Tried as a patch on 2026-12-23, not finished: a wrapper round `.view` that runs `clk`, `q0` and `q1` as `#LT` does (`.view` isn't
  below `#LT`), and `.view` hidden (`content-visibility`) while `raw > 0` (a frame's first pass) and the bank holds two steps. 32 bodies
  at 30 fps, `framecost.js`, one run: style + layout 0.94 in the tower and in rain, 1 ms more paint of 146–230 ms, the same states, and
  17 of 17 frames painted the same to the pixel. At 60 fps nothing changes. To check first: a field on a widget's face keeping
  its focus, the art styles' own animations, Firefox and WebKit.
- **Spheres only:** 1.5–2.5× faster per step, about a third more bodies (48 → 64) at equal fps.
- **Contact slots read by anchor name** (from js-minus-js; `../../COMPARISON.md`): pick a partner's anchor name with a
  two-level `if()` and read it with one `anchor-size()`, so K slots per body make pair rules O(N·K). Caveats: the value
  arrives in layout (a size container restyles its subtree inside layout every dirty pass, ~1.5 µs per rendered
  anchor per pass, js-minus-js ENGINE_NOTES 34, 40); choosing partners still needs the broadphase. First: a
  microbenchmark against the per-pair rules at 64 bodies.
- **Touch on iPhones and iPads:** Safari's slider follows a finger only if it lands on the thumb, but places the thumb by its
  layout width. A thumb scaled over the whole arena (`transform` on `::-webkit-slider-thumb`) might catch every finger and
  still read right. Untested: there is no iOS here, and WPE has no such touch code.
- **AVBD** (Giles, Diaz and Yuksel, SIGGRAPH 2025): stable stacks at few iterations, but a per-body 6×6 LDLᵀ in calc
  and per-contact warm-start registers. Prototype in JS first.
