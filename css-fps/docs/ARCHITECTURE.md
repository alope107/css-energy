# How riftlab.css works

A first-person physics sandbox in one static page with no script: walk and jump around a room with platforms at
several heights, carry and launch its boxes and balls with a tractor gun, and open two portals with a rift gun that bodies (and you) pass through. `src/gen.py` generates
the engine (CSS + markup), `src/build.py` wraps it with `src/page.html` and `src/ui.css`.

## 1. What comes from where

| Part | Source |
|---|---|
| State in layout, read back through view timelines (registers), the clock and time bank, two steps per frame | css-physics, unchanged (`../../css-physics/docs/ARCHITECTURE.md` §1) |
| The solver: predict, broadphase, box/box SAT, sphere/box, the Gauss–Seidel batches, split impulse, friction, sleeping, digests, owner-named gates | css-physics's `src/rigid3d.py`, the module its `gen3d.py` runs too: `gen.py` builds the model and calls the stages (`broadphase` with a `plane_mask` hook for the portal holes, `ray_cast` with the player skipped, `contacts`, `final_state`, `optimize`) and the emit/render helpers; `rigid3d.css` has the page CSS both use, `simp.py` the calc() simplifier |
| Pointer from hovered grid cells, the press as `:active`, the pick ray cast (sphere and box slab tests), the hold blocks per body, the body renderer (pose props, explicit inherit, face lighting) | css-physics |
| Decoding a small integer code with one `if()` (a portal's surface into its frame, quaternion and yaw: `decode()` in `gen.py`) | js-minus-js's instruction classes, which pick results with `if()` on `--op` |
| Typed keys read back through a font: GSUB over the typed text makes a glyph advance carry the answer, the field's width is read by a view timeline (`keyfont.py`) | js-minus-js's readback font (`readback/mkfont2.py`), which reads its editor's text a column per frame |
| An input edge latched in a register and consumed on the first live pass (`AP`, `KC`, `JB`, `WP`) | the frame-locked registers of js-minus-js's editor scan (`--rbtp`, `--rbsc`) and css-physics's `GI` latch |
| The key-parity font, the player body and its jump, platforms as finite planes, the FPS camera, the tractor and rift guns, portal holes and teleports, the portal windows | new here |

## 2. Input

What a key can show CSS (probed in Chrome 153: `experiments/keyactive.js`, `typekeys.js`, `keyfont.js`; Blink's source):

| Source | What CSS sees | Held state? |
|---|---|---|
| Arrow keys, wheel, Space/PgUp/PgDn on the document | the root scroller moves (scroll timelines) | no: one 40 px smooth scroll per keydown, then nothing for the OS's repeat delay, then repeats; only the last key repeats |
| accesskey (Alt+key; Ctrl+Option on a Mac) | the element is focused and gets one synthetic click per keydown | no, and it needs a modifier |
| **Space on a focused button, checkbox or summary** | **`:active` from keydown to keyup, through the autorepeats** | **yes: the only one** |
| a printable key in a focused text field | its text (only through layout: `:valid` and a `pattern` give one bit) | no: a character per keydown and per repeat |
| any other key on any other focused element | nothing | — |

Two of those combine: **a text field inside a button**. Space's keydown in the field isn't handled by the field (text
is inserted on keypress), so it bubbles to the button, whose default handler (`HTMLElement::HandleKeyboardActivation`,
no check of the target) holds it `:active` until keyup; every other key types into the field. The arrow keys move the
field's caret instead of scrolling (the page doesn't scroll at all now).

- **The page's focus** is `#kb`, a hidden `type=text` field (`autofocus`) inside `#app`, the page's `<button>`. The
  pointer grid is a `<label for="kb">`, so a click anywhere gives the field the focus back (a press focuses the button
  first; the click then focuses the field). Weapons and reset are grid cells, not controls, which would take the keys.
  (A password field would have avoided macOS's press-and-hold accent menu, but Chrome's UA sheet forces its text to
  discs with `!important`, so its text can't be read.)
- **The key font** (`src/keyfont.py`, inlined as WOFF; Chrome rejected the WOFF2) turns the field's text into its
  width. Each tracked key has a bit (`KEYS` = w a s d e 1 2 3), every glyph carries an 8-bit state, and eight GSUB
  chain lookups run a left-to-right automaton: lookup k sets bit k of glyph i to bit k of glyph i − 1 (already done,
  in the backtrack) flipped if glyph i is key k. A last lookup turns every glyph followed by another into a zero-width
  one, and the last glyph is `3 s + 6` px wide at 32 px (`field-sizing: content`). So the width is, per key, the
  parity of how often it was typed, wherever the caret was: an arrow key moves the caret and later keys land mid-text,
  which a last-character reading would miss. A marker after the field (`.km`) has a view timeline; `.ptr` reads it as
  `--kx`. Every character the field can get is in the font, and the space glyph is in the lookups, so Chrome shapes the
  text as one run (its word cache splits runs at spaces only when no lookup involves the space glyph).
- **Presses.** `#LT` keeps the state it saw on the last live pass (`KC`); a key was pressed since if its bit flipped
  (`kf<k>`). A hold is only presses: one, the OS's repeat delay, then repeats (30 Hz on Linux, ~90 ms on macOS by
  default), and only the last key pressed repeats.
- **Space walks, exactly** (`--kbw` while `#app` is `:active` and no grid cell is). With a letter pressed after it,
  diagonally: Space's hold doesn't depend on its repeats.
- **W S, A D are latched** per axis (registers `S`, `L`, `R` on `#LT`): a press sets the direction; a run of presses
  shorter than `RUNMIN` (0.2 s) is a press that may become a hold, kept until `BRIDGE` (0.65 s) after it started,
  which covers the repeat delay; once repeats came, the latch lets go `RELEASE` (0.12 s, past macOS's repeat interval)
  after the last one. Before repeats confirm a hold the speed is capped at 0.6, so a tap moves ~55 units. `--fW`
  (walk), `--fX` (strafe), −1…1. Measured with a keyboard-like 500 ms repeat delay (`tools/keys.js`): motion from
  ~45 ms after the keydown, no pause, stops ~220 ms after the keyup (the arrows' scroll took ~250 ms: Chrome's smooth
  scroll added to it).
- **E jumps**: a press is kept in `JB` (1 + its time on the clock) for `JBUF` (0.15 s), so one made just before
  landing still jumps; `--jb` is 1 while one is pending.
- **1, 2, 3 pick a gun** (`--wsk` on the live pass that sees the press; a bar tile's press is `--wsel`, as before).
- **Mouse look.** CSS has no pointer lock, so the pointer's position is the look: css-physics's grid of hover cells
  gives `--sx/--sy` (view px from the centre), the look's yaw is `YT + YP + sx × LOOKX` and its pitch
  `PITCH − sy × LOOKY` (±69° across the width, ±45° up and down), so moving the mouse turns at once. Past `EDGE` (380
  px from the centre, the outer tenth each side) `#LT` keeps turning `YT`, up to `SPIN` (2.4 rad/s) at the edge, so the
  view can turn all the way round. The crosshair is the screen's centre; the aim ray, walking and strafing follow the
  look. The camera is two elements: `.look` (the pointer's part, eased over 80 ms, since the hover cells are 10 px =
  1.4°) around `.cam` (`YT + YP` and the eye); both pass the eye down with explicit `inherit`. The weapon bar is part
  of the grid (cells tagged `q0 q1 q2 qr` by build.py), so pointing at it keeps the hover; a separate element there
  would drop the hover and snap the look to the centre. Leaving the window does that too.
- **Press:** `#app:has(.gr:active)` gives `--att` (not on the bar's cells).
- **The press edge** `pe = att × [AP = 2 tm]`: `AP` counts the live passes a press has been seen on (0…3, written
  from `#LT`, 0 once released), so a press acts once (pick, launch or portal shot): with a mouse on its first live
  pass, on a touch screen on its third (below).

### Touch

On a touch screen (`@media (pointer: coarse)`: `--tm: 1`): a move pad bottom left, a look pad bottom right, jump,
fire and swap buttons beside it, the tool bar at the top, and the rest of the screen to tap. **Two fingers work two
pads at once** (true dual stick), and the buttons work while both are down.

**Why not scrollers.** Chrome makes one gesture of all the fingers on a page, and everything CSS sees of a gesture
(scrolling, `:hover`, `:active`, clicks) comes from it. Probed with CDP touch on a touch-emulated phone
(`experiments/touch/multitouch.js`, `frames.js`): the first finger's drag latches the scroll to its scroller and a
second finger on another scroller only moves the first by the fingers' centroid (60 px of the second moved the first
30); two fingers landing together scroll nothing; a second finger's tap gives no `:active`, `:hover` or click; separate
iframes (same-origin or out-of-process) don't help (Blink sends a whole touch sequence to the first touch's document).

**Sliders.** One element does take its own finger's touches: Blink's range input (`SliderContainerElement::
HandleTouchEvent` reads `targetTouches`, the touches whose target is that slider, and sets the value from the point
projected on its track). Two sliders under two fingers follow both at once (`sliders.js`). The touch-action of a
slider's container is forced (`pan-y` in a horizontal writing mode, whatever the rotation), and a slider only slides
along its axis unless it has a `rotate()` in its transform (`CanSlide()`); `rotate(0deg)` lifts that lock. A slider's
value is 1D, and it keeps its value when the finger lifts.

- **2D from one slider: a pose swung every frame.** A pad is a slider four pads long (`PADP`, 160 px). Flat, the pad
  covers the track's first pad length: the value is the finger's x. Turned 90° and shifted, it covers the last: the
  value is its y. Each touch move sets the value from the pose laid out then, so the value says which axis it
  measured: no phase bookkeeping. `flip.js` checks two fingers moving together give each slider's x and y in turn.
  The two pad lengths between are a dead band: a finger that slides past the pad's edge keeps the slider, and with
  the halves touching, pushing up past the top read as x = 1 every other frame (on a phone the view jerked sideways
  while looking up or down); now it clamps in its own axis up to 2 pads past the edge.
- **The pose flips once per frame.** A time-based animation aliased with the frame rate (30 fps headless sampled one
  pose for long runs), and a flip-flop keyed on the document time didn't flip at all. What works: a register cell in
  `.tpz` counts style passes (`--PC`, mod 4), and Chrome runs exactly two passes a frame while a register keeps moving
  (it re-runs style and layout once when view timelines are stale after layout; `passes.js` advances 2 a frame), so
  `floor(PC / 2)` alternates per frame. A frame with one pass just repeats a pose.
- **Reading it back.** A view timeline on the slider's thumb (`::-webkit-slider-thumb { view-timeline }` works), in a
  wrapper five pads wide (`.tp`, `overflow: hidden`; the pad itself is `overflow: clip`, which isn't a scroll container),
  `contain` range: `--pa`, `--pb` on `.ptr` are the thumb's place along the track (view timelines ignore the transform,
  so the pose doesn't move it). `#LT` decodes: t < 2 PADP is an x, above it a y, and keeps the last of each (`XA YA`,
  `XB YB`) and when the measured one last changed (`UA`, `UB`).
- **A finger shows only by moving.** A slider keeps its value after the lift and a resting finger sends nothing, so a
  pad's push counts while its value keeps changing: in full until `FADE[0]` s pass without a change, fading out by
  `FADE[1]` (move pad 0.1 → 0.35 s, look pad 0.06 → 0.24 s). After a lift the view turns on about 0.16 s at full
  speed (it was 0.5 s, ~1.4 rad, with a hard 0.5 s cut); a reading that comes late (a slow frame) dips the speed
  instead of stopping it. A change is anything over `PEPS` (0.0003 of the pad, 0.05 px; layout resolves 1/64 px):
  at 0.002 the frames' coalesced positions of a jittering finger often fell under it. No
  per-finger lift reaches CSS (probed: `:user-valid` flips once, popover light dismiss needs a click to re-arm, the
  scroll gesture doesn't start on a horizontal-first drag because of the slider's `pan-y`, `padscroll.js`, `rotta.js`).
  A real resting thumb jiggles (a contact patch, not a point); whether a phone reports that jiggle, and how often,
  is the open question: `experiments/touch/jitter.html` (a script page, not the game) shows the move rate and the
  longest gap per resting finger.
- **No browser gestures on the pads.** The slider's container forces `touch-action: pan-y`, so a vertical drag on a
  pad started a scroll gesture: nothing on the page scrolls, but on a phone it moved the address bar and resized the
  viewport, so the view rescaled and the pads moved under the finger ("jitters like wild" looking up and down, on a
  phone). `touch-action: none` on the input itself cancels it (`rottan.js`: a vertical drag scrolls 65 px with
  `auto`, none with `none`; the slider still follows).
- **Move pad** (`.tpA`): a stick, its centre at rest; `TDEAD` (0.1) dead zone, full at `TFULL` (0.8) of the way to the
  edge; it adds to `--fW`/`--fX` while held and wakes the player (`UA`, `TP` mirrored onto `#LS`). A landing (a change
  while not held) sets the coordinate it didn't measure to the middle until it's measured.
- **Look pad** (`.tpB`): a stick too (the same dead zone and reach): while held pushed it turns `YT` at up to `TSPIN`
  (2.8 rad/s) and the pitch, a new register `PT` (clamped ±1.2; `.look` reads it as `--cpt`), at up to `TPITCHV`
  (1.4 rad/s). Let go, it stops turning (after `TSTALE`, like the move pad) and the pitch stays.
- **Jump, fire, swap** (`.tbJ`, `.tbF`, `.tbS`): sliders twice the button's size, sliding back and forth (`--tsl`,
  173 ms), so any landing gives a new value: a press is a change after `BGAP` (0.15 s) without one, a landing, so a
  finger resting on a button and jittering presses once (`VJ`, `VF`, `VQ` the values, `UJ`, `UF`, `UQ` when they last
  changed; the values start at −0.1, below any reading, and count changes only once written, so the first reading at
  load isn't a press). Jump flips `JC`, which
  `KST` folds into E's bit (an E press for the jump latch and the wake); fire is a press (`--fch`) aimed at the
  crosshair (the aim ray's tap offset is zeroed for it); swap (`--wch`) selects the next gun.
- **What a tap gives** (one finger): `:active` on the tapped element for 150 ms *after* the lift (Blink's
  `kMinimumActiveInterval`), with `:hover`, which stays. So a tap elsewhere fires through the tapped cell (`AP` lets
  the press act on its third live pass: `--sx/--sy` reach the engine a frame after `:active`), and the top bar's
  `.qt` cells pick the gun. Taps work only with no other finger down; the buttons work any time.
- No easing on the look (`.look { transition: none }`, in the last section of ui.css so it wins): `.look` eases the
  mouse's 10 px hover cells over 80 ms, but the look pad changes the pitch every frame, and a transition retargeted
  every frame restarts from where it hasn't moved: on the main thread the pitch stayed put for the whole push and
  jumped at the end; on a phone the view jittered up and down every frame. (Mouse look on a desktop may lag the same
  way while the pointer keeps moving; not looked at.)
- `#kb` has `inputmode="none"` (a tap on the grid focuses it: no on-screen keyboard); `#app:active` doesn't walk on
  touch; `touch-action: none` on the page.
- Tested by `tools/touch.js` (two-finger walk and look, jump while walking, fire, taps; fingers jiggle 0.6 px). CDP
  sends a move about every second frame, so an axis-aligned drag with no jiggle can alias with the pose (every move
  measuring the other axis); a phone delivers one move per frame while the finger moves. Played on a phone by the user (2026-11-29): the address-bar jitter and the long turn after a lift came from there.

## 3. The engine (what changed from css-physics)

- **The player is body 0**, a sphere (r 22, four times the density). It sleeps like any body, and walking wakes it
  (its `aw` adds the walk latches, read on `#LS` as `SWl`/`SXl`, Space, and any key press: the key state against
  `KCl`). Its predicted velocity eases toward
  `--fW × WALKV` along the facing; faster than walking (a portal exit) it keeps its momentum and steers only 2% per
  step until it has slowed. Its spin is zeroed: it never rolls.
- **Jumping.** `gnd` (L0, from the current state, so it needn't wait for this step's contacts): the player is on the
  floor, on a platform's top, or near a body below its centre while hardly moving up or down (standing on a box). A
  pending jump (`jb`) on the ground sets the predicted vertical velocity to −`JUMPV` (580: ~105 units up). In the air
  the velocity is kept, and the walk only steers it by `AIRC` (3%) per step, so a jump carries its run-up.
- **Platforms** (`PLATS` in `gen.py`: a step 60 high, a block 130, a ledge along the back wall at 220, an island at
  170) are axis-aligned blocks whose faces are finite planes. Each face is a plane group of the solver (`U<k>` the
  top, `G<k><side>` the sides; one against a room wall is left out), passed to `broadphase` as `planes`, and
  `plane_mask` (`plat_mask`) switches it off unless the body is where that face holds it: the top while the body's
  centre is over it and above it (2 units of slack), a side while the centre is beside it (its extent plus half the
  body's radius), below the top, above the bottom (bottom − R), and no more than `PDS` (30) inside. So a body under a
  ledge passes up through it and lands on it (a one-way platform), and a block's corner is two planes. Every awake
  body tests every face at L0 (19 faces: ~20 cheap props per awake body); only touching ones reach the narrowphase.
  The rift gun's ray is slab-tested against each platform: one nearer than the room's surface stops the shot (`pbk`,
  no portal); portals go on the six room surfaces only.
- **The yaw** is `YT` (the edge band's turn, `#LT`) + `YP` (the turns the portals gave the player, LP) + the pointer's.
- **The eye** is the player's centre raised by `EYE` (50); the aim ray `RD` is the look's forward direction (the
  screen's centre, `gen.py` "the eye and the aim ray").
- **Tractor gun** (weapon 0). Pick pass `pk` (press edge, nothing held): css-physics's ray cast over every body but the
  player, the nearest hit within `RANGE` latched into `GI`. Holding (`hd`): the held body's state comes from its block
  (gated `GIr = i + 1`), and a spring-damper (`TR_K`, `TR_C`, clamped at `TR_AMAX`) pulls its centre to
  `eye + (R + HOLD) × aim`, with gravity off and strong angular damping. Launch pass `ln` (a press while holding):
  the body's velocity becomes `LAUNCH × aim` and `GI` drops to 0. Switching weapon drops it.
- **Rift gun** (weapons 1, 2). Shot pass `ps`: the ray's parameter to each axis's plane in its direction, the
  nearest of the three is the surface (1 floor, 2 ceiling, 3/4 the walls at x = ∓WX, 5/6 at z = ∓WZ), the centre
  clamped so the ellipse (`PW` × `PH`) stays on it; a wall portal may sink `PSINK` into the floor (hidden by it) so
  the player's centre fits through. Registers `PAs PAx PAy PAz`, `PBs …`; `s = 0` is "not placed".
- **Surface frames.** Each surface has a fixed frame (t, b, n), right-handed, n into the room (`FRAMES` in `gen.py`).
  `#LS` decodes `sA`/`sB` into the frames, the on-surface flags `oA1…oB6`, the frames' quaternions and the yaw facing
  along and against each wall's normal, each with one `if()` (`decode()`).
- **Holes.** While both portals are placed (`pp`), each body's plane-contact flag is multiplied by `1 − ho`, where `ho`
  is 1 if its predicted centre is inside a portal's ellipse on that plane (the walls of one axis are one contact
  group in css-physics: the hole tests the wall on the side the body is). A held body gets no hole.
- **Teleport (LP, a level after the last one).** At LF, `tpA{i}` is 1 for a body whose final centre is behind A's
  plane by less than `PDEEP`, inside A's ellipse, not held, both placed. On LP, blocks gated on it redeclare the
  body's writeback: with `(a, b, c)` its coordinates in A's frame, position `cB − a·tB + b·bB − c·nB`, velocity and
  spin by the same map, orientation `q_B · (0,0,1,0) · conj(q_A) · q` (the map is a rotation: 180° about b, between the
  two frames). Same for B to A. For the player, `YP` turns too: wall to wall by the walls' yaw difference, out of a
  wall after the floor or ceiling to face out of it, into the floor or ceiling unchanged. A portal shot wakes every
  body (`NSC = 0`), so what rests where a portal opens falls in.
- **Globals** `GI WP YP PA* PB*` are registers written from LF (`NGI`, …); the clock, the key state `KC`, the jump
  `JB`, the latches, `AP` and `YT` from `#LT`. `--rst` resets them to `#INI`'s start state. Gravity is fixed; css-physics's shake, gravity switch, touch input and Firefox/WebKit fallbacks are gone.

## 4. Rendering

- `.view` animates the eye (`X0 Y0 Z0`), the yaw (`YT`, `YP`), the portals, the weapon and `GI` from the registers' timelines.
  `.cam` is `translateZ(PERSP) rotateX(PITCH) rotateY(yaw) translate3d(−eye)`: the eye sits at the perspective
  distance, and Chrome clips the walls that pass behind it.
- **Portal windows.** A portal is a plane (`matrix3d` of its frame, 0.6 off its surface) with a rim and a window:
  `overflow: hidden`, an ellipse, holding the room again (`.vc`). The window's `perspective` is the eye's distance to
  its plane and its `perspective-origin` the eye's foot point on it, and `.vc` maps the world by the inverse of the
  teleport (B's frame onto (−t, b, −n) of A's). That off-axis projection onto the window's plane is exactly what the
  eye sees through the hole: checked against a render from the mapped eye (`experiments/portal.py`, the same pixels).
  In the copy, the wall of the portal it looks out of (it would cover the window) and that portal are hidden;
  portals there are flat discs (no recursion). Through a portal you see yourself: body 0 draws as a drone in the
  copies and is hidden from its own eye.
- **What restyles per frame.** Everything that follows the eye is a non-inherited property pulled with an explicit
  `inherit` only where used (`.cam`, the windows, the spheres' discs): as inherited properties on `.view` they
  restyled every element of the three copies every pass. The spheres' discs, which turn to the eye, have their own
  wrappers (`.discs > .dw`), so a box's wrapper and faces never restyle when only the eye moved. `.view` zeroes the
  keyboard and pointer inputs for its subtree.
- **Platforms** are static faces in `.room` (so in all three scene copies), each placed once by its own rule
  (`.pq<k><face>`): a top with a lit edge, the sides, and a bottom for the two off the floor.
- **HUD.** The gun, the weapon bar and the portal pips are drawn inside `.view` (they read the weapon and the
  portals there); the clickable slots are page elements laid over the bar; the tractor beam hangs off `#L0`, which
  has the held body projected onto the screen (`Ngsx`, `Ngsy`).

## 5. Cost

Headless Chromium 153 (`node tools/cost.js out/riftlab.html`), 2026-11-28, on a loaded machine (load average 3–6;
not interleaved, unleased: read as rough):

| | style per pass | per frame | rAF |
|---|---|---|---|
| idle (everything asleep, the player too) | 1.1 ms | 2.2 ms | 61 fps |
| walking | 5.8 ms | 12 ms | 58 fps |
| strafing | ~6 ms | 12 ms | 57 fps |
| sweeping the mouse (all asleep) | 0.9 ms | (5 passes per move) | 55 fps |

At idle 9 elements restyle per pass (`IDLE=1 node tools/restyled.js`): `#LT` and the clock's register cells, which
move every pass. (The first version measured 0.3 ms idle because its clock registers were never written: `.rt`'s
explicit inherit of `NTP`/`NDB` was missing, every pass was live, and the physics ran a third fast at 60 Hz.) While
walking, about 3 ms of a pass is the solver, the rest the three scene copies; before the explicit-inherit change in
§4 a walking pass was 9.7 ms.

The platforms and the key font (2026-11-28): walking measured against main's build with `tools/walkcost.js` through
`../shared/js/ab.js`, 6 interleaved rounds (unleased, load average ~12): ratio 0.95 (IQR 0.73–1.18), no measurable
change. The page grew from 1.5 to 2.4 MB (275 contact groups instead of 85: the platforms' faces for every body).

## 6. Limits

- Chrome only: `if()`, `field-sizing`, typed arithmetic. Firefox and Safari aren't attempted.
- The room is six planes and the platforms are axis-aligned blocks (finite planes): no slopes, no inner walls, nothing
  that moves. Portals go on the room's six surfaces, not on platforms. A body balanced past a platform's edge (its
  centre off the top) falls: the top only holds centres over it.
- One mouse button: the tractor's pick and launch are one click each; there's no gentle drop (switch guns to drop).
- No portal recursion; nothing but bodies interacts across a portal (contacts don't reach through it).
- Keyboard: two letters can't be held at once (only the last pressed repeats; there's no keyup in CSS), a tap moves
  ~55 units (the latch can't tell it from a hold for 0.65 s), and a letter stops ~0.2 s after its release. Space is
  exact but only walks forward; a letter pressed before Space stops repeating, so its latch lets go: press Space
  first. A repeat delay longer than ~0.6 s shows as a short slowdown. The arrow keys do nothing (they move the hidden
  field's caret). The field keeps everything typed (a few thousand characters an hour of play), reshaped per key.
- macOS: holding A, S or E in a text field opens the accent menu (press-and-hold) instead of repeating, so those keys
  would only latch for 0.65 s. Not checked on a Mac; if so, `defaults write com.google.Chrome ApplePressAndHoldEnabled
  -bool false` turns it off for Chrome.
- Mouse: no pointer lock, so the look is the pointer's position (and the edge band); the look snaps to the centre
  when the pointer leaves the window, and tips down while you point at the weapon bar. The look moves in 10 px
  hover cells, eased.
- Touch (§2 "Touch"): a pad sees a finger only while it moves: a perfectly still thumb fades out within 0.35 s (the
  look pad 0.24 s), and a lifted one walks or turns on for that fade. Taps (fire where tapped, the tool bar) work only with no
  other finger down. A landing measures one coordinate; the other waits for the first move. The fade times are a guess until jitter.html has numbers from a phone.
