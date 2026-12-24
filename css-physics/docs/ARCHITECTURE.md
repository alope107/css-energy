# How rigid3d.css works

Every physics step is evaluated by Chrome's style engine; state survives between frames by being written into layout
and read back through scroll-driven animations. `src/gen3d.py` emits one *engine* (CSS + markup) per body count;
`src/build3d.py` wraps engines into pages with `src/page3d.html` and `src/ui3d.css`. The solver's stages (broadphase,
narrowphase, the Gauss–Seidel solve, the final state, the lowering: cssgraph's dead values, inlining, inheritance and shared names) and the emit and
render helpers live in `src/rigid3d.py`, which css-fps (`../../css-fps/`) runs too; `src/rigid3d.css` holds the page
CSS both use. `gen3d.py` builds the model and calls the stages; its docstring and `# ---- …` section comments, and
rigid3d.py's, follow this document's structure.

## 1. The frame loop

```
          ┌────────────────────────── layout ───────────────────────────┐
          │ register elements <i id=rK> positioned with top/left = f(N*) │
          └───────────────┬──────────────────────────────────────────────┘
                          │ view-timeline progress (one timeline per axis)
                          ▼
#LR1…  animations q2..qM sample the register timelines → state props X0 Y0 … SC0 … (spread over nested readers)
 └ #LS  which bodies are awake, what the pointer holds
     └ #LT  clock (animation clk → --now) + time budget (TP, DB via registers q0/q1)
         ├ #LO  what is drawn over the scene: the grab overlay, the drag hint
         └ #LK  the lock: hidden in a pass with nothing to do below
             └ #LG  what this step does with each body (flags)
                 └ L0 … L(NLEV-1)  the solver: one nested element per level, custom props inherited downward
                     └ .regs  register elements whose top/left = var(--N…) (the next state), a group per body
```

- **Two passes per frame.** Chrome recalculates style and lays out; when view timelines are stale after layout (the
  registers moved) it does both once more in the same frame. A pass steps if a step's time is due: at 60 fps the first does,
  and the second only takes the new state to the bodies ("The lock" below); in a slow frame both step.
- **Timestep** `1/RATE`, RATE 60 (90 until 2026-12-22, HISTORY.md "RATE 60"). #LT banks time (`TP` last step, `DB` bank; `live` = 1 when enough is banked): steps
  faster than real time are skipped, slow frames run in slow motion. `TP` comes back from its register up to 1.6 µs off, also
  above `--now`; the time since it is wrapped at 100 s (the clock's period) with a margin of 10 µs for that. Without one
  (until 2026-12-23) a load could, by chance, step twice in every frame of its first second.
- **No dependency cycle:** the next state goes through layout and timelines, never a custom-property reference.

### Registers

- A value `v ∈ [lo, hi]` (`RANGES` in `gen3d.py`) is an element offset in a 1,000,000 px scroller (`.regs .sc`):
  `top = (HS + lo·k − v·k) px` with `k = (HS + 1)/(hi − lo)`, unclamped (`cssgraph.readback.offset`: a value past the
  range puts the timeline before or after it, and the read-back's fill mode `both` holds the end value); its
  `view-timeline` progress drives `@keyframes qK { from {--X: lo} to {--X: hi} }`. Precision: the timeline resolves
  1/16 px; `var()`'s 6 significant digits bind first (`../../shared/exp/regs/pack/REPORT.md`).
- Two registers per element: `view-timeline: --tA block, --tB inline` (`top` and `left`).
- Prior art (Jane Ori's 2025 automatic CPU Hack and others): `../../PRIOR_ART.md`.
- Per body: x, y, z, the orientation's 3 values, vx, vy, vz, wx, wy, wz and the sleep counter `SC`. The orientation's
  are modified Rodrigues parameters, `OA OB OC` = `v / (1 + w)` of the unit quaternion with w ≥ 0
  (`src/solver/orient.py`, css-fps's too). The solver works on quaternions and rebuilds one from the registers only
  where it's read, under that reader's gate (a simulated body at L0, an asleep neighbour's matrix at L1, a sphere's
  final turn, the pick and the grab): nothing per body on #LS. LF writes the step's quaternion back as 3 values, and
  the render (`.bd`, rigid3d.css) builds the matrix from `--Ri --Rj --Rk`. Why this form and not the quaternion's x, y,
  z: HISTORY.md "The quaternion's vector part". Globals: `TP`, `DB`, `GI` (held body), `GOX/GOY/GOZ` (grab offset, body
  frame), `GT` (ray parameter), `GYP` (previous gravity).
- Timeline names are hoisted with `timeline-scope` on nested `.ts` wrappers of 24 names each (3× cheaper per lookup
  than one long list in Chrome 141; in 153 a scope check is a linear scan and they cost the same), **above** `#RB`
  (inside `.rz`, rendering vanished).
- `TP`/`DB` are written from `#LT` (`.regs.rt`), every other register from the last level: the grab's and the sleep
  counters' in one scroller, then a scroller per body (`.rg`, 6 elements), skipped while the body sleeps ("The lock").
- **Read-back readers.** The read-backs are spread over nested elements, `#LR1 > #LR2 > …` (5 at 32 bodies, 2 at 16: one
  fewer than `cssgraph.readback.reader_count`; `READERS=` overrides). Each frame Chrome walks, for every animation whose timeline moved,
  every other animation on the same element (`CancelIncompatibleAnimationsOnCompositor`, ~50 ns a pair, in the paint
  phase, which style and layout timings don't show): 422 read-backs on one element cost 4.2 ms a frame at 32 bodies, 2.1 ms
  spread over 6 (BENCHMARKS.md). An extra reader costs a restyle per step (it inherits the values above it), so not
  more. The freezing tools stop the readers' animations and bake the values on `#LS` (`tools/lib/physics.js`).
- **Animated elements hold nothing else.** Where an element's animations set custom properties, Chrome applies all its
  declarations twice: without the animated values, then with them (`ApplyAnimatedStyle`: other declarations may read them). So
  the start values under the read-backs (the scene's) are on `#INI`, which every reader inherits from, `#LS` runs no
  animation, and `#LT` leaves the bodies' flags to `#LG`.

### Why the wrapper stack looks the way it does

`.ptr > .ts… > #RB > .rz > #LR1… > #LS > #LT > (rt regs) + #LM > #LW > #LO + (#LK > #LG > L0 > L1 > … > LF > .regs)`

- `.ptr`: the pointer (`--sx/--sy`, `--att`), a finger's place in touch mode ("Touch" below), and the camera yaw. `#RB` gates the
  pointer by `--att` (nonzero only while it is down); `.rz` zeroes `--sx/--sy/--yaw`, so hovering or dragging doesn't
  restyle `#LS`.
- The readers and `#LS` have the state; asleep, nothing in them changes. `#LT` changes every pass (the clock), but passes down only
  non-inherited or state-derived values, so the solver isn't restyled while the scene sleeps (idle at 32 bodies went
  from 13.6 to about 1 ms per frame).
- `#LM`, `#LW`: plain wrappers that keep L0 out of #LT's every-pass child restyle; #LM is also Firefox's re-match
  clock (§6).
- The levels below L0 don't use the pointer: L1 zeroes it. `#LO` does: the grab overlay (ring, pin, tether) hangs there. It works
  out the grab point on the screen itself, from the registers, so that it is right in the passes that skip the levels;
  while the pointer is up it has no boxes (`display: none`), so no style.
- The drag hint, a hand over the plank (body 3) from 3 s after the load until the first drag, hangs off `#LO` too.
  `--Npull` is 1 while a body is held and the pointer is over 4 units from the grab point (a click isn't a drag);
  a paused 40 ms animation runs only then and keeps `--seen` at 1 once it has ended: a latch in every engine
  (a transition with a huge delay isn't one in Firefox: it starts none for a change an animation made).

### The lock

A frame's second pass seldom steps, but the state it inherits is new, so until 2026-12-23 every level and every register
element was restyled in it, for nothing. Worse, that wrote the registers' places again from `var()`'s 6 digits, up to
0.25 px from where the step had put them, so the next frame found every timeline moved and restyled every reader and every
moving body once more before its step.

- **`#LK` is `content-visibility: hidden` in a pass with nothing to do on the levels** (`--go: 0`, #LT). Nothing in a hidden
  subtree is styled or laid out: the register elements stay where the step put them, and their timelines stay active and
  say the same, so the readers above keep the state. In the next frame's first pass no timeline has moved: it restyles `#LT`
  and what steps, no reader and no body.
- **`--go` is 1** when the pass steps and a body is awake (`--st`), while reset is pressed, and when a pointer and its register
  don't agree yet (`|att − sign(GI)|`): it came down (the pick) or went up (the body is let go).
- **A sleeping body's registers are hidden by themselves** (`.rg`, `#g<i>`, by `--ac<i>`) in the passes that step. Each group has
  its own scroller, so what a hidden one's timelines say doesn't change with anything outside (zoom, resizing).
- `--go` and `--st` aren't inherited; `#LM`, `#LW` and `#LK` hand them on (`inherit`), so `#LO` isn't restyled with them. The
  bodies' flags on `#LG` are declared under `--st: 1` alone; they are 0, their initial value, in any other pass.
- **`#LW` has `contain: layout size`:** showing or hiding `#LK` marks the boxes above it for layout, up to the first whose size
  and layout are contained. Without one that was the document's root: 5,400 boxes looked at in both passes, 0.8 ms a frame.
- **`animation: open .1s`** on `#LK` and `.rg` keeps them shown in the page's first frames (an animated value wins over the
  lock): a register element that was never laid out has no timeline.
- Chrome only: `@supports (scroll-initial-target: nearest)`, which it alone has. Firefox and WebKit make one pass a frame, so
  they have no second one to save.
- `LOCK=0` builds without it. A step is the same with and without, from the same state: `tools/samestep.js`.

## 2. The solver levels

Every quantity is a registered `<number>` declared at a level (`#L<k>`), inherited downward and read with `var()`.
Each declaration sits in a **gate**, an `@container … style(--flag: v)` rule, so unneeded work is never declared.

| Level | Contents |
|---|---|
| **L0** | Prediction (gravity, grab spring, kick), quaternion integration, box rotation matrices, broadphase flags per body/plane group and body pair, neighbourhood digests, the mouse ray cast. |
| **L1** | Narrowphase for near pairs: box/box face-axis SAT with reference-face selection and the edge × edge axes, sphere/box closest point (sphere/sphere and body/plane need none). |
| **LB = 2** | Every body against the tray planes, **first**: solved last, a stack's floor push never reached the bodies above within the step. |
| **LB+1 … LB+NBT−1** | Round-robin rounds (circle method, `SCHED`): each body meets at most one other per round, so each pair is solved once per step in a fixed Gauss–Seidel order. Not bottom up: a contact whose lower body hasn't had its own support yet this step counts on it if that body was still (`STANDS`, `Solve.standing` in solver/solve.py). A pair's contact geometry sits at its round's level. |
| **LF** | Final state (velocities rederived from displacement), sleep counter, writeback values `N*`. |

NLEV ≈ N + 3 (51 at 48 bodies). **Shared names** (cssgraph's `lower(share=)`, from #L2 on): a property declared and
read on one batch level only is non-inherited, so different levels share names (`zn0, zn1, …`): a third fewer
`@property` rules at 64 bodies.

### Contact model (position level, split impulse)

- **Box vs plane:** one contact at a soft support patch. Per box axis k, `e_k = h_k (n·col_k)`, the
  deepest corner is at `dm = d0 + Σ|e_k|`, and the patch centre sits at `w_k = |e_k| / (PATCHC + dm − |e_k|)` along
  each axis: the centroid of the penetrating corners for a flat box, the corner for a box on its corner. The patch
  reaches `h_k (1 − w_k)` either side of the centre: the whole face for a flat box, nothing on a corner.
  **Sphere vs plane:** the support point.
- **Box vs box** (`boxpair.py`): one reference face per pair (ties to the lower index). The patch is the incident box's,
  from the same closed form as on a plane, as a rectangle along the face's axes and clipped to the face; the contact is
  at its middle, at the depth there or half the deepest corner's, whichever is more. The whole solve is in the
  reference face's frame, once per face (the two gates `p{a}_{b}uA/uB` already had a copy each): there the reference
  box's inertia is diagonal, its levers are the point itself, and the incident box's axes are the nine cosines the
  separating-axis test has. In world space the same contact took over twice the operators. A pair gets its contact when the face axes find the boxes within `NEAR` (0.3 px) at the predicted positions, and none
  of the nine edge × edge axes parts them (`edge_gap`: the face axes alone let boxes passing edge to edge collide
  12 px apart).
- **Solve:** `hit` cancels this step's approach velocity; `push_out` moves older overlap apart beyond `SLOP` (capped at
  `MAXCORR`), added to the position but not to the velocity, so depenetration never launches bodies. It moves
  the bodies without turning them, so only their masses resist it. Restitution above `BOUNCE_THR`; Coulomb friction
  with the effective inverse mass along the slide; torsional friction (μ·pn·patch radius); rolling resistance (`ROLL`,
  `ROLLB`); sleeping partners have inverse mass 0.
- **Shock propagation** (`Solve.pressed`): the planes are solved first, so what a pair pushes into them stays until the next
  step. So the lower body of a vertical contact counts as `SHOCK` (0.1) times as light, and a body doesn't move into a plane
  it touches (`hn{i}`: the sum of their normals) at all, however hard a pair pushes it there: its inverse mass is 0 along
  that axis (`fr{i}{x|y|z}`, in full from 15° into the plane on, `INTO`), and along every axis for a push within the friction
  cone (`gi{i}`: from 45° to 26° off straight, `SLIDES`, `STICKS`). Both only for what is left of the push once it has stopped a
  body on its way off the plane, or toward the other one. It takes none of the push's torque within 60° of straight onto what
  holds it (`TORQUE_CONE`), unless they collide fast in the air, and against a wall it first gives up the spin that closes the
  contact (`Solve.torque_share`). What each of these is for: HISTORY.md "Bodies pushed into floors and walls".
- **Gauss–Seidel velocities:** a contact reads the bodies' velocities, as it reads their positions, after the step's
  earlier batches (`Totals.velocity`, `Totals.spin`). In the plane batch it reads them after the body's earlier planes
  (`Solve.meet_next`), on the same element: a body on one plane pays nothing for it. But for a box pair's friction, which
  takes the spin the step began with: a box on two others is turned by the first and turned back by the second, and
  friction that answered the turn between pushed it sideways (HISTORY.md "Boxes sliding off two supports").
- **Tipping torque** (`box_tip`, `solve_pair`): one push at the patch's middle can't hold a box whose centre of mass is
  elsewhere, a box half off another for one. So `hit` acts wherever in the patch it cancels the bodies' relative turn
  about the patch's two axes this step, and `LEVEL` (0.3) of a resting face's tilt with it: a 2 × 2 solve, clamped to
  the patch. Past the edge the clamp holds and the box tips; an edge or a corner has no patch, so no torque. The
  normal's effective mass and approach speed are both taken at the point moved toward the centre of mass (`lever`).

### Accumulators

Any round can touch a body, so each keeps running totals instead of sums over all partners: position x,y,z,
velocity vx,vy,vz and spin wx,wy,wz, starting from the predicted ones. `K{i}{c}` (syntax
`'*'`, inherited) is the latest total; a round touching body i declares `J{par}{i}{c} = K + contribution` and the
next element aliases `K = J` (one `var()`, no fallback chain). `JP{i}{c}` holds the last batch's totals; LF reads
`var(--JP, var(--K, init))`; the turn is `h · w`. In css-fps the velocity that goes back to the registers is cut to what the
body moved by (`kv{i}`, `M.KEEPS`): held between two contacts it would keep the push of the last one, which the push-out
had taken back.

### Gating: what makes a sleeping or sparse scene cheap

- **Flags** from L0/L1, tested as `style(--flag: 1)`: `ac{i}` (awake, and this pass advances time), `np{a}_{b}` (pair
  near), `tcp…` (touching), `p{a}_{b}uA/uB` (reference face), `nw{i}{F|C|X|Z}` (near a plane). `BOOLQ=1` tests
  `style(--flag)` instead (about 0.3 µs per rule cheaper, within noise in the engine; always true in Firefox).
- **Owner names.** Every rule owned by body i, or by a pair whose lower index is i, is
  `@container b{i} style(--gate){…}` at every level from L1 down. L0 computes the name in rules it has anyway
  (`rigid3d.name_bodies`): `--A{i}: b{i}` under `ac{i}`, `--A{i}: if(style(--nb{i}: 1): b{i}; else: )` under `as{i}` (Chrome
  parses an `if()`'s condition anew every time; without `if()`, every body always named:
  §6, §7), and `--AN: q var(--A0,) var(--A1,) …`, and
  **every** level has `container-name: var(--AN)`, so each level finds the name at its parent (Chrome 141 also didn't
  re-match deeper named rules; not reproduced in 153, `../../bugs/README.md`).
- **Costs** (BENCHMARKS.md §2): a present name is found at the parent (0.2 µs, 0.8 µs with a false `style(--flag: 1)`).
  An absent name skips the style() but walks every ancestor's name list: about 0.2 µs + 0.6–0.9 ns × depth × names in
  a microbenchmark, about 0.2 + 0.01 × depth µs in the engine. With few names present that still beats an unnamed
  `style()` (unnamed rules at the round levels made a 64-body one-body drag about 20% slower, HISTORY.md); with all awake the form doesn't
  matter. Rules nobody matches are the N² floor: about 3 per pair (narrowphase, solve, alias), 4 ms per pass at 64 in
  a one-body drag, growing like N² × depth.
- Spatial cells were a dead end (HISTORY.md).

### Sleeping and waking

- A body moving less than `SLEEP_DX`/`SLEEP_DA` per step counts `SC` up to `SLEEP_K` (45), is "ready", and sleeps
  (SC = SLEEP_K + 1) unless it touches a body that isn't. `SC` is tested against half-integers (asleep: SC > 45.5):
  it comes back from its register a hair off (§7). Stillness is displacement, not velocity (resting boxes carry
  phantom split-impulse velocity), and a step undoing the previous one counts as still (resting boxes rock by a hair).
- Wakes on shake, reset, gravity change, grab, or a moving body coming near.
- **Awake before the hit:** a wake takes effect the next step, and a sleeping body is immovable, so one woken by the hit
  itself was a wall to it: the ball bounced off and the sleeper woke with no speed (until 2026-12-23). While anything
  sleeps, the digest words of a body faster than `FAST` (60 px/s; `--fa<i>`, on #LG) also count what it will be near
  `LOOK` (1.25) steps later. A sleeper it hits then moves as an awake one does (`tools/hitcheck.js`); in a row of touching
  sleepers the ones behind the first wake a step or so apart, so they can still get less. A slower body wakes what it
  touches a step late: resting boxes carry up to a step of gravity (27 px/s) as speed, and with `FAST` at 20 they counted,
  6–7% of a step while a 32-body pile settled (at 60: 0.997, A/A 0.986). The pair flags don't look ahead (HISTORY.md).
- The knobs (environment): `SLEEP_K`, `SLEEP_DX`, `SLEEP_DA`, written per 1/90 s step and scaled to the page's in
  `solver/settings.py`, where both projects' physics settings are; css-fps sets only its own, smaller `SLEEP_DX`. A body that rocks by more than the thresholds every step never sleeps, and it blocks every body touching it.
  The "undid the last step" test misses this rocking, which is in the position correction (the stored velocity leaves
  that out). A box leaning on others in the 32-body rain scene rocked 0.01–0.015 rad and 0.05 px a step. css-physics's
  0.12 px and 0.0128 rad settle that and every other test scene (0.03 and 0.0008, the values before 2026-12-22,
  didn't, nor did raising either one alone). css-fps has 0.03 and 0.0128: raising `SLEEP_DX` there (0.06 is enough)
  keeps the lab's stack awake: the counts run a few passes apart, the bottom box sleeps first, and the jolt to the
  boxes above restarts their counts and wakes it. `experiments/sleep/README.md` has the
  sweeps: settle times, and how far bodies move when re-woken at rest, which is what too eager a sleep costs.
- Nothing stops a body that is tipping slowly (under the thresholds for `SLEEP_K` passes) from sleeping, except the
  wake cascade: a cluster sleeps a body at a time, and a neighbour that still moves wakes the early sleepers. Anything
  that makes a cluster sleep all at once (HISTORY.md) also freezes the slow topplers.
- **Digests:** each awake body sums its near flags into decimal words, body i as digit `i % 6` of word `i // 6` (6
  significant digits survive `var()`); the sum over all bodies tells every body whether an awake, moving or not-ready
  body is near. Gates: `mix`, `anyrd`, `fa` (fast, while something sleeps), `pk`, `bk`, `nb` (asleep, near an awake body).
- Scenes start a body asleep only if it rests **on the floor** (`scene_decls`); each scene's `#INI` rule declares every
  body's `--isc`.

### Grabbing

- On a press's first pass a camera ray (`PERSP`, `TILT`, `CAM_TY`, `CAM_DIST`, matching `.cam` in `ui3d.css`) is cast
  against every sphere and box slab; the hit is latched into `GI` (index + 1, N+1 for a miss), `GT`, `GO*`. Holding
  reads only the held body, through blocks gated on `GIr = i+1`; a spring-damper pulls the grab point to the ray. Those blocks (one
  per body and pointer) name a container, `held`, that `#LW` and `#LG` have only while `GIr` isn't 0. By the register, not the pointer: the
  held body has its block on the step after the pointer went up, too.
- Mouse: hover cells get `anchor-name` on `:hover`; a zero-size marker anchored there has a view timeline giving
  `--sx/--sy` (in WebKit a slider does, §7). Touch (`@media (pointer: coarse)`): each finger gives what the mouse gives.

### Touch

Each finger is a pointer of its own: where it is (`--sx`, `--sy`), whether it is down (`--att`), a ray, a grab, a ring. It
holds a body from the frame after it lands, by the point it touched, for as long as it is there, moving or not. `src/touch3d.py`
is the page's side; how CSS can tell where each finger is, without script and without a gesture, is in
`../shared/py/fingers.py`, which css-fps's sticks are made of too.

- **Reading.** Over the arena lie a sensor per finger and a cover (`fingers.stack`). A sensor is a range input, which follows
  its own finger anywhere and whose one number holds x and y, with an SVG `<set>` that holds a class while a finger is on
  it. The second sensor is there only while the first is in use, so each finger finds a free one, and the cover takes any
  finger more. `touch-action: none` on the arena: a gesture would take every finger's touches away. (The page is one
  screen, so there is nothing to scroll.)
- **Slots.** Finger `s` has the mouse's names with `_s`: `--sx_1`, `GIr_1`, `GOX_1` (`touch3d.of`); the first has the plain
  ones and shares the mouse's rules. What only the later slots need is declared for touch screens alone (cssgraph's
  `Program.media`), so a page with a mouse runs none of it. `GI` holds every slot's body, a digit in base N + 2 each: the
  highlight still needs one animation per body. `FINGERS=n` builds a page with n (2).
- **Picking.** The slots share one ray cast (`--ray`): a finger that lands in the same pass as another picks in the next. A
  fingertip is as wide as a body here, so a body the ray misses by less than `--pad` (24 px) is taken too, after every body
  it hits (`solver/ray.py` `BESIDE`); it is held by its nearest point, and so comes to the finger.
- **Two fingers on one body** pull with the mean of their two springs, and turn it. The sum is twice the stiffness, which a step
  of 1/60 s can't take.
- **The ring** is drawn round the finger, 88 px wide: a finger hides the mouse's 16 units.
- **Shake.** The button has a latch as well: `:active` comes 100 ms after a finger lands, ends when it drifts, and never
  comes beside another finger.
- **What is left of Chrome's gestures:** a lone finger's moves only come once it has gone 8 px (15 on a desktop), and then all
  of them: the body stays where it was taken, then catches up in about 0.1 s. With a second finger down they come at once.
- **A sensor is free again once a frame has shown its finger's lift.** With both in use, a finger that lands within a frame of
  another's lift is on the cover, and does nothing until it lands again. A frame is far shorter than anyone's fingers here;
  it takes a stalled page.
- **Other browsers** grab nothing by touch. Safari's sliders follow only a finger that lands on their thumb, and Firefox has
  its own names for a slider's parts, so the readings stay where the sliders rest, a place no finger can be (`REST`), and
  that counts as no finger. The shake button works.
- **Checked** by `tools/touchcheck.js`, with real touches: held 2 frames after landing, dropped 2 frames after the lift, within
  3 px of the finger (what the spring gives), two fingers in every order. The readings are within 1.5 device px of the finger
  at device scales 1 to 3. On Android's own input path (the emulator, the touch input alone: `experiments/touch/fingers-android.js`)
  two fingers landing in one report each get their sensor, and every frame reads as Chrome told the page.
  By someone's own fingers on a real phone, every frame judged: `experiments/touch/fingers-hand.js` (`../shared/README.md#device-lab`).
- **Cost** (BENCHMARKS.md "Touch"). While a finger moves, Chrome runs one of the frame's two style passes inside layout: the
  sensors' thumbs are anchors, which no containment keeps from their ancestors
  (`ObjectIsRelayoutBoundary`), so `.stage`, a size container, is laid out again, and its contents are restyled then. Traces show
  it as layout; compare the sum (`tr.js`'s `all`).

## 3. Rendering

- Laid out in fixed px (1 world unit = 1 px) inside `.view`, scaled once with `transform: scale(100cqw / VW)`
  (per-element `cqw` cost about 70 µs per element per pass).
- `#w{i}` animates its pose from the registers' timelines (`v{K}`) into **non-inherited**
  `--Rx --Ry --Rz --Ri --Rj --Rk --Rg`; `.bd` pulls them with explicit `inherit` into a `matrix3d`, and faces get
  lighting by `color-mix` from the rotation columns (3× cheaper than inherited registered props in every face).
  Safari 26 doesn't re-apply those explicit `inherit`s: there the children read inherited copies instead (§7).
- A ball needs no matrix, only its rings turn: `rotate3d()` straight from `--Ri --Rj --Rk`, which are the axis times tan(angle / 4).
- Shadows are blurred floor discs sized and faded by height.

### Art styles (`src/art3d.py`)

The "style" radios restyle the same scene: original (the look above), pencil, neon,
widgets. `ART=<name>` picks one at build time (for timing a style).

- **Scoping.** The radios are `#app`'s first children (their labels are in the controls row). A style's static rules
  (page colours and fonts, arena, tray, discs, rings, scenery) are scoped to `#app:has(> #a-NAME:checked)`; original
  has none. The `>` matters: a `:has()` without it searches `#app`'s whole subtree (the engine, 5,040 pointer cells)
  once per style pass for each style, as soon as anything restyled in that pass tries one of its rules (+11–18% per
  pass at 16 bodies; HISTORY.md). Rules on what moving bodies restyle every frame (`.bx`, the faces and their
  `::before`, `.sp`, `.sh`, `.bw`) are inside `@container art-NAME { … }`, a name the style's static rule puts on
  `.cam`: for a style not picked, each costs one failed lookup. The original page costs what it did without the
  styles (BENCHMARKS.md "Art styles").
- **Shading.** Each style lights faces with its own tone function of gen3d.py's per-face term `lam`
  (hatch density for pencil) and builds the face's background from it, in one `.bx` rule and one rule per face
  index. A long literal (a texture's `url()`) goes in a declaration of its own, without `var()`, so it's parsed once,
  not on every restyle.
- **Widgets.** `art3d.widgets_html` puts real HTML controls into the faces of bodies 0–3 (the same four boxes at every
  count) and the discs of the first two balls, hidden (`display: none`, so they cost nothing) unless the widgets style
  is picked; their rules are per-frame ones (inside its container query). Some drive the engine through the inputs
  its own controls use, on `#app` and gated by the style's radio: SHAKE (`--kick`), reset (`--rst`), zero g, gravity
  up and the magic word (`--gy`). Toggles that act on the whole page (zero g, gravity up, disco) are checkboxes among
  `#app`'s children, labelled on the faces, so their `:has()` is anchored; the ones that act on one body (the TV's
  power, the brick's mood, the 8-ball) are tested within its `.bw`. `tools/widgetcheck.js` checks them.
- **Firefox** doesn't match a `@container` rule again when the container's name changes ([2027807](https://bugzilla.mozilla.org/show_bug.cgi?id=2027807)),
  so a style picked after load never reached the bodies there. In Firefox the per-frame rules' selectors also carry
  the style's `:has()` (an `@supports (-moz-appearance: none)` block), which it re-matches; the plain rules are in
  `@supports not (-moz-appearance: none)`.

### SVG filter effects (`src/fx3d.py`)

Neon does its per-pixel work in an SVG filter, which the compositor runs (on the GPU where there is one). The
file also has the image helpers css-fps shares.

- **Emitted light (neon).** One filter on `.view`: the bright pixels (`feComponentTransfer` gamma), blurred at three
  radii, added back as bloom, multiplied into the picture as light falling on what's near, and blurred anisotropically
  and shifted down as reflections on the floor. WebKit doesn't run it on the composited scene (§7): neon there is
  unlit.
- **Effects** are an SVG filter on `.view` (pencil's wobble), drop shadows, static `.arena::before`/`::after` layers
  (paper grain). The compositor re-runs a filter on every frame in which something under it moves (BENCHMARKS.md).

## 4. Pages and builds

| Command | Output |
|---|---|
| `COUNTS=16 PLAIN=1 python3 src/build3d.py out/x.html` | One engine, readable names, a `<!--BODYINFO …-->` comment. **What the test tools expect.** |
| `python3 src/build3d.py out/x.html` | `out/x-N.html` per count (8, 16, 24, 32), linked to each other; `out/x.html` copies the `DEFAULT` (16). Their CSS is in linked stylesheets (below). The deploy builds this as `index.html` (`../deploy/assemble.sh`). |

Every count is its own page with its own engine; the count picker is links. Engines are generated in parallel;
non-PLAIN ones get a name prefix (`PFX`) and minified names: the prefix letter and at least two base-36 digits, so
that no engine name is a two-character shared name (`--K0`–`--K5`, the WebKit face-colour copies, were the 48-body
engine's `K` + one digit, so Safari 26 lost the faces' colours there). `build3d.py` checks that no custom property the
shared CSS uses is one an engine registers, but for gen3d.py's `SHARED_NAMES`.

**Stylesheets.** A published page links its CSS as sheets named by what they hold (`build3d.py SHEETS`, each a run
of `===` sections, in cascade order). Shared by every count, so cached once for all of them, in `out/x/`: `page`
(layout, scene, controls, touch input), `engine` (the wrappers, register cells and face lighting every engine
uses), `art`. The count's own, in `out/x/N/`: `properties`, `readback` (register keyframes, the readers, #LS, #LT, #LG), `predict`
(#L0), `narrowphase` (#L1), `solve-L<a>-L<b>` (the Gauss–Seidel batches, cut into runs of levels of about
`SOLVE_SHEET` = 10 MB: one sheet at every count since the pages stop at 32), `next` (the last level), `input` (grab, pick, shake,
reset overrides), `gates` (container names, the lock), `scenes`, `registers`, `bodies`. The largest is 6.6 MB (32 bodies); the build
fails past 20 MiB (Workers serves at most 25 MiB per file). A rule only matches its own level, so the solver's
sections group the step's blocks by level without changing any level's order. PLAIN pages (and `SHEETS=0`) keep the
CSS inline: the tools read and rewrite it. Load and step cost against the single inline sheet: unchanged
(2026-10-24, 16 and 64 bodies, interleaved, unleased).

### The talk's page (`TALK=1`, `src/talk.py`, `talk.css`, `talk.html`)
One page for a talk. 2D: an empty playfield, squares drop in one at a time and make a triangle. The 3D step: the camera
goes once around, slowly, while more cubes drop in and fill the triangle out to a pyramid; when it has come to rest a ball
flies in and knocks it over, and then the page is the player's (the pointer and the buttons are off until then). It is one engine, not a 2D one and a 3D one, so
there is no hand-over to hide:
- The pyramid is 3 x 3 cubes, 4 crosswise, 1: its middle row is the triangle, in one plane, and every row stands on its own
  with nothing above it, so the others can drop in after it. With 2 x 2 in the middle the triangle's upper squares would
  hang over the places behind them; the 3 x 3 - 2 x 2 - 1 pyramid turned by 45 degrees can be filled too, but its corner
  points at the camera and it looks like a tower.
- `--entered` is how many bodies are in play, a keyframed number (`talk.css`). The others wait at their start states, out of
  view, taken out as css-fps takes bodies out (`read_back`'s `off`), and enter with their start state's velocity. A plane
  doesn't stop what comes in through it, but it does rub on it, so the ball's front wall and the cubes' ceiling
  are masked on their way in (`plane_mask`; the ceiling pushed the cubes down and aside, and they landed sliding).
- Nothing guides the cubes: each falls from above the view, a little off its place, tilted and turning (`loose()`, drawn by
  `SEED`), and lands as the physics has it. The next one falls on cubes at rest, so a start that stands once stands
  again (8 of 8 live runs in Chrome at 26 to 42 fps ended in the same places, to the pixel, 2026-12-23); most seeds' triangles don't, so a new shape or solver needs a new look for
  one. Into 3D before the last square has dropped, the rest fall at once and it may come down.
  It stands in Firefox too, since that re-matches the gates in a frame's second step (§6).
- `--flat: 1` (2D) is an override gate at LF, before the reset's: a square's next z and turn out of
  the plane are what they were, its velocity across it 0. The rest of the solver is unchanged; in the plane its answers are 2D.
- The camera is 7 registered numbers, animated on `.eng`: a point looked at, yaw, pitch, zoom, and `--persp`, 1 / distance.
  1 / distance, because an orthographic view is then a small number (2e-6) and not an
  infinite one, and going from one to the other is an ordinary animation. The last frame is css-physics's camera exactly.
- The pointer's ray (`talk.Lens`) starts near the scene, not at the camera: from 500000 px away, `var()`'s 6 digits lose the
  bodies.
- The steps are radio buttons before `#app`; each has its own pointer grid, a label for it, so a drag gives the focus back
  (in Firefox only a click does). A step's rule holds its final values and the animations into it fill
  backwards only, so none is left running.

### gen3d.py knobs (environment)

| Knob | Default | Meaning |
|---|---|---|
| `NBOX`, `NSPH` | 8, 8 | body counts (min 4 each); set from `COUNTS`; `NBOX_FIX` overrides the box count |
| `RATE` | 60 | steps per second. 90 is stiffer and overlaps less in a squeeze, at 1.5× the steps; the sleep limits and `MAXCORR` follow it |
| `STANDS` | 1 | contacts count on the lower body's support before it is solved (above) |
| `SLEEP_K` | 45 | still passes before sleeping ("Sleeping and waking") |
| `SLEEP_DX`, `SLEEP_DA` | 0.12, 0.0128 (css-fps: 0.03, 0.0128) | a still pass moves less than this many px and turns less than this many rad |
| `ROLL` / `ROLLB` | 0.06 / 0 | rolling-resistance arm for spheres / boxes |
| `PATCHC` | 1.0 | box/plane support patch weighting constant |
| `SCENE`, `SCENE_LIST` | tower | first scene and the list (tower, rain, stack; also calm, pair, field) |
| `BODIES_JSON` | — | a JSON file replacing the 8 hand-made bodies and, optionally, adding scenes (`tools/bodies8.json`) |
| `BOOLQ` | 0 | gate 0/1 flags with `style(--flag)` (Chrome only) |
| `HYPOT1`, `FFQ` | 1, 1 | Firefox: `1 * hypot(…)`; Firefox-only names and #LM re-match clock (§6) |
| `TRAY`, `FIELD_GAP` | 1, 6 | tray scale (benchmarks only: the camera doesn't follow); field spacing |
| `OWNSET` | 01234 | gate families with container-name ownership (ablation knob) |
| `LOCK` | 1 | 0: the levels and registers restyle in every pass ("The lock"; ablation knob) |
| `READERS` | by count | elements the read-backs are spread over ("Read-back readers") |
| `PFX`, `MINIFY` | — | set by build3d for multi-engine pages |

### Scenes

`SCENES` has hand-placed 8-body tower and rain. **Stack** (`_stacks()`) puts every box in stacks of four to six, the widest
at the bottom, and the balls along the back wall. For the others `_extend()` adds an 8×5 floor grid, then upper layers offset by
half a cell and dropped (rain: its 24 drop columns, then a higher set). **Field** shelf-packs every body at rest on the
floor, `FIELD_GAP` apart, so it loads asleep: the sparse-regime scene (`tools/sparse.js`).

## 5. Where the time goes

[BENCHMARKS.md](BENCHMARKS.md) §1 (ablation, N² costs) and §2 (cost per construct). Property count, not arithmetic,
is the bottleneck.

## 6. Firefox

Runs in Firefox 159+ (158 needs `layout.css.scroll-driven-animations.enabled`; the page says so). Checked in 157 (with
the pref), 158, 159 DevEdition and 160 Nightly, 2026-10-17: on a static state every property on every level matches
Chrome to float noise, after these changes (Chrome cost: BENCHMARKS.md §1 Firefox, within noise):

| Firefox behaviour | Workaround |
|---|---|
| `style(--x)` (no value) is always true on a registered property | `BOOLQ=0`: 0/1 gates are `style(--x: 1)` |
| Negating `hypot()` negates its arguments, leaving it unchanged: `100 - hypot(3, 4)` is 105 (also in a subtracted `min`/`max`/`sign`/sum, through `var()`) | every `hypot(` becomes `1 * hypot(` in the finished CSS (`HYPOT1=0` off) |
| No `if()` (the names `--A{i}`) | `@supports not (width: if(…))`: every body always named on #L0 (also Safari, §7) |
| Style-container rules aren't re-matched when the container's value changes through an animation (all state does): gates kept their first result | Firefox re-matches the subtree of a size container whose size changed: Firefox-only, #LM's box is sized from `--ffk = any × now` (two incommensurate periods), so it changes every frame while anything is awake (padding alone doesn't trigger it); its height follows the time bank instead, `--ffb = any × DB`, which every step spends: a frame longer than a step runs two passes on one `now`, and the second one's gates must follow too. #LW restores the arena's size (`VW × --u`); `--u` is registered so its `100cqw` resolves on `.arena`, not #LM (`tools/overlaycheck.js`). `FFQ=0` off. |
| No typed division before 158 | the view's scale is declared twice, `scale(tan(atan2(100cqw, 900px)))` then `scale(calc(100cqw / 900px))`: without typed division the second is dropped |
| Intersecting 3D planes drawn in document order (a shadow over its body) | the shadow comes first in each body |
| A style query matches what a transition ends with before the transition counts: the drag hint's hand went `display: none`, was back for the length of its fade (its animations started again) and went once more. In a few drags of a hundred only its own animation ended then, and its two parts' ran on, unseen (2026-12-24; no small page reproduces that yet) | in Firefox the parts take `display: none` themselves and the hand `animation: none` (`ui3d.css` "Drag hint"): an element's own `display: none` always ends its animations |

Three are unreported Firefox bugs, with reproductions in `../../bugs/` (hypot, style-query re-match, boolean query).

**Left as they are:** one step per frame (Firefox samples view timelines once per tick; two in a frame longer than a step), so 60 steps/s at
60 Hz, just `RATE`: real time, with nothing to spare when frames are slow; whole bodies composited in document order (a box resting on another can draw
behind it; sphere rings draw over the disc); touch grabs nothing ("Touch" above).

## 7. Safari (WebKit)

Runs in Safari 26+ (scroll-driven animations, `timeline-scope` and anchor positioning arrived in 26; style queries on
custom properties in 18). Checked in Linux builds of the WebKits those Safaris are made of (WPE, headless): `BROWSER=webkit
WEBKIT=26.4 bash tools/smoke.sh 16`, with 26.0, 26.2, 26.4, 27.0, 27.3 or trunk (`../../shared/README.md#webkit-by-safari-version`).
`tools/xcheck.js` finds every value on every level within 1.2e-2 of Chrome's in all six, mostly within 2e-3 (BENCHMARKS.md §1
WebKit). The talk's page passes `make talk-check` whole in 26.4 and 27.3, its drags too. `if()` came with 27.3: older ones take the fallback by themselves, `NOIF=1` makes a newer one take it. The real Safari
on the Mac host (`BROWSER=safari`, 26.6.2 on 2026-10-25; a whole session in one command: `../../shared/SAFARI.md`) has what these
builds leave out: Core Animation's drawing, a Mac's mouse, its frame rate.

| WebKit behaviour | Workaround |
|---|---|
| While a mouse button is down `:hover` stands still ([195832](https://bugs.webkit.org/show_bug.cgi?id=195832), every version): only what was `:active` at the press can get it. The grid of hover cells had none once a drag left the pressed one, `--sx`/`--sy` fell to 0 and the body flew to the middle of the view | the grid is off in WebKit, and the first touch sensor's slider reads the mouse (`src/webkit_mouse.py`): x and y packed in its one number, for WebKit's rounding: y exact, x within 6 px (standard deviation 2 px; the grid's cells are 10 units). A wide scroller of its own keeps the thumb's view timeline exact |
| A pressed element loses `:active` 200 ms after the press, a slider always (26.2 to 27.3, [334059](https://bugs.webkit.org/show_bug.cgi?id=334059)) | a SMIL latch says that the button is down (`<set begin="fg0.mousedown" end="fg0.mouseup+0.001s">`), as for a finger |
| A class animated by SMIL goes into every element with the same attributes, for good ([MRE](../../bugs/webkit-smil-class-shared.html)) | each latch has an `id` (`../../shared/py/fingers.py`) |
| No `if()` before Safari 27.3 | Firefox's fallback (§6), on a feature query: every body always named on #L0 |
| `tan()` of `atan2()` of a relative length (`100cqw`) comes out wrong in Safari 26 (degrees read as radians: 1.6197 for 1; probably [323108](https://bugs.webkit.org/show_bug.cgi?id=323108), fixed in Technology Preview; `../bugs/webkit-tan-atan2-relative.html`); the view was scaled by `tan(atan2(100cqw, 900px))` | typed division (Safari 26) is declared after it and wins; `experiments/safari/probe.html` B2 prints the values |
| `var()` of a registered number keeps 6 decimal places, as CSSOM serializes a number (Chrome and Firefox keep 6 significant digits): `1e-8` is 0, `45.999999` stays | registers read back a hair off (46 as 45.999999, −1600 as −1599.999924) and Chrome's rounding hid it; WebKit's exact tests on them woke every sleeping body on every pass (a 16-body tower never slept; one box rocked in a two-step cycle). `SC` and `GYP` are compared with a margin of 0.5 |
| An animated registered `<integer>` isn't rounded ([327925](https://bugs.webkit.org/show_bug.cgi?id=327925)) | why the margin and not `<integer>` registers |
| An explicit `inherit` of a registered non-inherited property isn't re-applied when the parent's value changes (Safari 26.0 to 27.2; WebKit before 318999@main, [321094](https://bugs.webkit.org/show_bug.cgi?id=321094)): `.bd` kept the rotation and `.sh` the height of their first resolution, so bodies slid without turning and snapped to their angle when something else restyled them; faces kept old colours after a restyle of `.bx` alone (an art style switch); and after one frame too short to step `--st` stayed 0 below `#LT`, so everything stood still. From 27.3 on, trunk too, the property follows and what a `calc()` on the same element makes of it doesn't ([325900](https://bugs.webkit.org/show_bug.cgi?id=325900), [337003](https://bugs.webkit.org/show_bug.cgi?id=337003)): nothing here reads one so, css-fps does (its §7) | behind `@supports (-webkit-backdrop-filter: none) and (not (width: inherit(--x)))` (WebKit without `inherit()`, which came with the fix) `.bw` copies the pose into inherited `--Qi --Qj --Qk --Qg --Qy`, `#LT` the step's flags into `--Qst --Qgo`, `.bx` its face colours into inherited `--K0`–`--K5`, and the children read those (`gen3d.py` "WebKit: explicit inherit"). Chrome and Firefox keep the explicit inherit (§3). `tools/statcheck.py` fails a page with an explicit `inherit` that has no copy, `tools/posecheck.js` checks every frame |
| An SVG reference filter skips composited descendants ([MRE](../../bugs/webkit-reference-filter-composited.html)): the pencil style's `filter: url(#art-pencil)` on `.view` doesn't reach the 3D scene, so its lines were straight in Safari | in WebKit (`art3d.py`'s `webkit` rules) the filter is on the scenery's planes instead (floor, ceiling, posts, rails), each its own layer; not on the bodies, whose faces repaint every frame they move (the filter on every face halved Safari's fps, BENCHMARKS.md "Safari") |
| One step per frame (timelines are sampled once per frame, as in Firefox): 60 steps/s at 60 Hz, just `RATE` (at 90 it was two-thirds speed) | left as is: slow frames run in slow motion |
| `page.screenshot()` flattens `preserve-3d` (it paints a software snapshot) | harness only: `picture(page)` (`../../shared/js/webkit.js`) is the frame the compositor drew |

Everything small loses relative precision through `var()` (a rotation increment of 1.5e-3 keeps 3 digits), which moves
contact normals by about 1e-3 against Chrome, and where it flips a gate (a box corner just touching) a handful of
values by up to 0.17: chaos, not a fault (smoke, sleep and grabbing behave as in Chrome). **Untested:** touch on iOS; it
should grab nothing ("Touch" above); the mouse's slider with a real mouse, whose place has fractions of a pixel since Safari
26.2. Drawing through Core Animation on macOS is checked by screenshots only (`tools/shots.js`, about 8 a second): safaridriver
has no screencast.

