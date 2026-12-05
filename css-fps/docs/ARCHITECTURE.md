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
| An input edge latched in a register and consumed on the first live pass (`AP`, `QS`, `WS`, `JB`, `WP`) | the frame-locked registers of js-minus-js's editor scan (`--rbtp`, `--rbsc`) and css-physics's `GI` latch |
| Arrow keys as root scrolling, the Enter jump, the gun wheel, the player body and its jump, platforms as finite planes, the FPS camera, the tractor and rift guns, portal holes and teleports, the portal windows | new here |

## 2. Input

What a key can show CSS (probed in Chrome 153: `experiments/keyactive.js`, `typekeys.js`, `keyfont.js`,
`password.js`, `enterwheel.js`, `enterlink.js`; Blink's source):

| Source | What CSS sees | Held state? |
|---|---|---|
| Arrow keys, Space/PgUp/PgDn on the document | the root scroller moves (scroll timelines) | no: one 40 px smooth scroll per keydown, then nothing for the OS's repeat delay, then repeats; only the last key repeats |
| **Space on a focused button, checkbox or summary** | **`:active` from keydown to keyup, through the autorepeats** | **yes: the only one** |
| Enter on a focused button | a click: the button's activation (here: toggling a popover) | no; and the click resets the button's `:active` (`EventDispatcher::DispatchSimulatedClick`), ending Space's hold |
| the mouse wheel | the scroller under the pointer moves | — |
| accesskey (Alt+key; Ctrl+Option on a Mac) | the element is focused and gets one synthetic click per keydown | no, and it needs a modifier |
| a printable key in a focused text field | its text, through layout (a font can turn it into a width) | no: a character per keydown and per repeat; but the field takes the arrows (they move its caret), and on macOS a held letter with accents (a, e, s, …) opens the accent menu instead of repeating |
| a printable key in a focused password field | the number of characters (one disc each: Chrome's UA sheet forces `-webkit-text-security: disc !important`) and one bit (a `pattern`'s validity) | no; and it takes the arrows too |
| any other key on any other focused element | nothing | — |

Letters were tried (branch history): a hidden text field inside the button kept Space's hold (its keydown bubbles to
the button) and read every key through a font whose GSUB made the field's width the parity of each key's presses
(`experiments/keyfont.py`, after js-minus-js's readback font). It worked in Chrome, but macOS's press-and-hold turns a
held A, S or E into the accent menu in any text field, and a password field, which has no accent menu, shows CSS only a
count and one bit per press. A link inside the button (Enter activates it, its click resets only the link's `:active`)
kept Space's hold through Enter, but with a link focused Space's keypress scrolls the page a screen at a time. So the
page's focus is the button, and the controls are what a button and the mouse can show:

- **Space is the next gun**: a press (`:active` rising, an exact edge; `QS` on `#LT` keeps Space, the pointer, the
  popover and the gun wheel's slot as last seen: Space + 2 × pointer + 4 × popover + 8 × (slot + 1)). Space was the
  forward walk (the one exact hold) and then a double-tap jump; with the arrows walking it does the gun.
- **The arrow keys are latched.** Two scroll-driven sawtooths on `.ptr` read the root scroll (`--wk`: 0–400 per 400 px
  vertically; `--yaw`: 0–2π per 3,600 px horizontally); on `#LT`, where the clock is, each axis keeps a latch in
  registers (`K`: the scroll seen, `S`: the direction, `L`: the last pass the scroll moved, `R`: the run's start). A
  run of scrolling sets the direction at once. A run shorter than `RUNMIN` (0.25 s) is a lone press that may become a
  hold: kept until `BRIDGE` (0.65 s) after it started, which covers the repeat delay; once repeats keep the scroll
  moving the latch lets go `RELEASE` (0.06 s) after it stops (Chrome's smooth scroll adds ~0.15 s). Speed is full once
  repeats confirm the hold; before that it is capped at 0.6, so a tap moves ~85 units. `--fW` (↑ ↓: walk) and `--fX`
  (← →: strafe), −1…1. Measured with a keyboard-like 500 ms repeat delay (`tools/keys.js`): motion from 40–70 ms after
  the keydown, no pause, stops ~250 ms after the keyup.
- **Enter jumps.** `#app` has `popovertarget` (`#jp`, a hidden manual popover): Enter clicks it, the popover toggles
  (`--jt`), and a flip since the last live pass is a jump, unless Space's hold or the pointer's press ended with it
  (their release clicks the button too). A jump is kept in `JB` for `JBUF` (0.2 s), so one pressed just before landing
  jumps as it lands; `--jb` is 1 while one is pending. Enter's click also resets the button's `:active` (it ends a held
  Space): that ruled Enter out as the jump while Space walked. An arrow held while Enter is pressed stops repeating (the
  OS repeats only the last key), so its latch lets go ~0.2 s later: in the air the jump keeps its velocity, and on
  landing the player stops until the arrow is pressed again.
- **The wheel steps the guns** too. The grid sits sticky (after the slots, held at the bottom, so the slots start at 0) in
  a scroller of its own (`.gw`) with 600 snapped slots of 120 px, so the wheel over the game scrolls that, one slot a
  notch (`scroll-snap-stop: always`), never the page; it starts at the middle slot. `--gw` is its scroll as a sawtooth,
  0–3 per three slots; `QS` keeps the slot seen (1 + it; 0 until the first live pass, which is no step). Down is the
  next gun, up the previous; from a gun picked on the bar it steps on from there. `--wsk` = the gun + 1 on the live pass
  that sees a step (wheel or Space); a bar tile's press is `--wsel`.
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
  `FADE[1]`. After a lift the view turns on about 0.16 s at full
  speed (it was 0.5 s, ~1.4 rad, with a hard 0.5 s cut); a reading that comes late (a slow frame) dips the speed
  instead of stopping it. A change is the reading switching halves since the last frame, or the measured coordinate
  moving over `PEPS` (0.00007 of the pad, 0.011 px, under a layout unit). The half switch is what catches a resting
  thumb: a slider's value only changes on a touch move, so a move that lands in the other pose than the last shows
  however small it is (Chrome drops a move that doesn't change the point at all, so the page's script and the
  slider see the same moves: `experiments/touch/jitter.html` measured them on a phone). Moves of 0.01 px held the
  pad in 75% of frames before (caught only as they crossed a layout unit), 100% with it (`tools/touch.js`
  "resting"). Fade times: move pad 0.18 → 0.4 s, look pad 0.1 → 0.25 s. No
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
- **A finger down that doesn't move.** A phone sends almost no touch moves for a resting thumb (a user's phone: 17 moves
  in a 3.5 s touch, one gap of 2.8 s), and Blink sends a lone non-cancelable move that left the slop region at most
  every 200 ms (`MainThreadEventQueue::ShouldThrottleAsyncTouchMoves`; the sliders' handlers are passive). So the pads
  also use css-physics's finger-down: the follower (`.fo` in `.tpz`) is a snap scroller whose snap area flips with the
  pose every frame, so it re-snaps after every layout, except while a scroll gesture is active
  (`LocalFrameView::ShouldDeferLayoutSnap`: the compositor is scrolling a node, which holds with nothing to scroll). A
  drag on a pad starts one: frozen for `GTH` (0.12 s) is `--gf`, and `FU` (when it last moved) is about when the
  gesture began; a pad whose last change is no earlier than `FU − GSL` (0.3 s) is held while it lasts (`--gh`),
  whatever the finger does. It is one bit for all the fingers: a thumb lifted while another stays down keeps its pad
  held until both lift. Repro: `experiments/touch/rest.js` (`NOMOVE=1`: a push, then no moves: held 0% before, 100%).
- **Gestures over the pads.** Effective touch-action is an element's own intersected with its ancestors' up to a
  scroller, so `touch-action: none` on `html`/`body` turned off the pads' panning (no gesture ever started over a pad):
  only `#app` has none; the page and the pads pan-y. The slider's container forces pan-y, so only an up-or-down push
  started a gesture, until the track became a scroll container (`overflow: scroll`, nothing to scroll): an element that
  scrolls an axis re-enables panning on it for itself and its content (`AdjustTouchActionForElement`), so a touch on
  the track or the thumb pans both ways. The thumb's view timeline then measures in the track (4 pads wide), not the
  wrapper. Nothing on the page scrolls on touch, so a pan moves nothing (and its unconsumed updates lift Blink's
  200 ms throttle).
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
  load isn't a press). Jump is a jump press (`--jch` into `--jfl`, as Enter's; `JB`, mirrored onto `#LS`, wakes the
  player while it's pending); fire is a press (`--fch`) aimed at the crosshair (the aim ray's tap offset is zeroed
  for it); swap (`--wch`) selects the next gun.
- **What a tap gives** (one finger): `:active` on the tapped element for 150 ms *after* the lift (Blink's
  `kMinimumActiveInterval`), with `:hover`, which stays. So a tap elsewhere fires through the tapped cell (`AP` lets
  the press act on its third live pass: `--sx/--sy` reach the engine a frame after `:active`), and the top bar's
  `.qt` cells pick the gun. Taps work only with no other finger down; the buttons work any time.
- No easing on the look (`.look { transition: none }`, in the last section of ui.css so it wins): `.look` eases the
  mouse's 10 px hover cells over 80 ms, but the look pad changes the pitch every frame, and a transition retargeted
  every frame restarts from where it hasn't moved: on the main thread the pitch stayed put for the whole push and
  jumped at the end; on a phone the view jittered up and down every frame. (Mouse look on a desktop may lag the same
  way while the pointer keeps moving; not looked at.)
- Main's keyboard input on a touch screen: a tap on the game is a click on `#app`, which toggles the jump popover
  in the same frame as the press's `:active` (the pointer test that tells a mouse release from Enter doesn't catch
  it), so on touch only the jump button jumps (`(1 − tm)` on the popover's flip); `#app:active` (Space: the next gun)
  is 0 on touch; the gun wheel's scroller (`.gw`) has `touch-action: none` (a swipe on the game would step the guns);
  `touch-action: none` on the page.
- `minimum-scale=1` in the viewport meta: the document is ~20 million px wide for the arrow keys' scroll, and a phone's
  Chrome widened its layout viewport to fit (up to 4×: 3660 px wide on a 915 px phone, the game drawn at a quarter
  size, and the arrow latches' sawtooth off its origin, so the player walked at load). Desktop browsers ignore it.
- Tested by `tools/touch.js` (two-finger walk and look, jump while walking, fire, taps; fingers jiggle 0.6 px). CDP
  sends a move about every second frame, so an axis-aligned drag with no jiggle can alias with the pose (every move
  measuring the other axis); a phone delivers one move per frame while the finger moves. Played on a phone by the user (2026-11-29): the address-bar jitter and the long turn after a lift came from there.

## 3. The engine (what changed from css-physics)

- **The player is body 0**, a sphere (r 22, four times the density). It sleeps like any body, and walking wakes it
  (its `aw` adds the walk latches, read on `#LS` as `SWl`/`SXl`, and an Enter flip: the popover against `QSl`). Its predicted velocity eases toward
  `--fW × WALKV` along the facing; faster than walking (a portal exit) it keeps its momentum and steers only 2% per
  step until it has slowed. Its spin is zeroed: it never rolls.
- **Jumping.** `gnd` (L0, from the current state, so it needn't wait for this step's contacts): the player is on the
  floor, on a platform's top, or near a body below its centre while hardly moving up or down (standing on a box). A
  pending jump (`jb`, Enter) on the ground sets the predicted vertical velocity to −`JUMPV` (580: ~105 units up). In the air
  the velocity is kept, and the walk only steers it by `AIRC` (3%) per step, so a jump carries its run-up.
- **Platforms** (`PLATS` in `gen.py`: a step 60 high, a block 130, a ledge along the back wall at 220, an island at
  170) are axis-aligned blocks. Each is one plane group of the solver per body (`P<k>`), a plane chosen per body and
  step (`plat_face`, given to the solver as `M.DYN`; `rigid3d.broadphase`/`contacts` take its normal and depth as
  props): the top while the body's centre is over it and above it (2 units of slack), else the side it is furthest out
  past (an x side or a z side), while the centre is below the top, above the bottom (bottom − R), within the face's
  extent plus half the body's radius, and no more than `PDS` (30) inside; `plane_mask` switches the group off when
  neither holds. So a body under a ledge passes up through it and lands on it (a one-way platform). One group per
  platform, not one per face: every group is rules each level tests every pass, and 19 face groups made walking ~8%
  dearer (4 per body now). The rift gun's ray is slab-tested against each platform: one nearer than the room's surface
  stops the shot (`pbk`, no portal); portals go on the six room surfaces only.
- **Teleport (LP, a level after the last one).** At LF, `tpA{i}` is 1 for a body whose final centre is behind A's
  plane by less than `PDEEP`, inside A's ellipse, not held, both placed. On LP, blocks gated on it redeclare the
  body's writeback: with `(a, b, c)` its coordinates in A's frame, position `cB − a·tB + b·bB − c·nB`, velocity and
  spin by the same map, orientation `q_B · (0,0,1,0) · conj(q_A) · q` (the map is a rotation: 180° about b, between the
  two frames). Same for B to A. For the player, `YP` turns too: wall to wall by the walls' yaw difference, out of a
  wall after the floor or ceiling to face out of it, into the floor or ceiling unchanged. A portal shot wakes every
  body (`NSC = 0`), so what rests where a portal opens falls in.
- **Globals** `GI WP YP PA* PB*` are registers written from LF (`NGI`, …); the clock, the inputs seen (`QS`), the jump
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
- **Sharp windows up close.** A window is a render surface (`overflow: hidden` around 3D content), and Chrome rasters a
  surface whose path to the screen has perspective at the device scale, whatever its size on the screen
  (`cc::EffectTree::UpdateSurfaceContentsScale`: `ComputeTransform2dScaleComponents` falls back under perspective).
  The window's texture was its 100×160 layout size, magnified ~14× at 40 units. So the window is laid out `K` times
  its size and scaled back (`scale(1/K)`; perspective, perspective-origin and `.vc`'s map times `K`: `scale3d(K, K, K)`, since the perspective
  distance scales too, a `scale(K)` left depth unscaled and moved the view at every step of `K`): `K` = `WSS` ×
  PERSP × the view's scale on the page / the eye's distance to the portal's rectangle, rounded, 1…`WMAX` (`gen.py`:
  0.6 and 4). A higher cap was sharper but, in software compositing, a screen-sized surface per frame near a portal
  stalled the player at a floor portal. Up close that cap left the last moments before going through badly magnified, so the window is cut
  to the part of the portal's plane on the screen: each corner of the view (15% larger, for the look's easing; the
  pointer's part of the look reaches the windows as `--lkx`/`--lky`, explicitly inherited) is cast onto the plane, the
  window is the box around the four hits inside the ellipse's box, snapped to whole units (a fractional box offset
  shifted the view a few pixels: Chrome rounds it in one place and not another), clipped by `clip-path: ellipse()`
  instead of `border-radius` while cut (`--crop`). If a corner's ray misses the plane the window is whole. `K` is the
  eye's need within a pixel budget for the box (`WAREA`: the whole window still gets at most `WMAX` at a 1280 px page),
  up to `KMAX` (256); a cut window is small, so up close `K` reaches tens. `experiments/cropcheck.js` checks a cut
  window against the whole one at the same `K` (identical pixels), `experiments/kjump.js` the steps of `K`. The spheres' discs are laid out `DSS` (3) times their size for the same reason
  (a layer under perspective is rastered from the scale at its corner, rounded): `build.py`.
- **Textures** (CC0, `../css-physics/textures/SOURCES.md`; the files are its `derived/`, inlined by `build.py` as
  `__TEX_<name>__`): tread plate floor (luminosity-blended, so the floor keeps its hue), concrete walls and ceiling
  (multiply), and one material per box overlaid on its lit colour (`ui.css` "each box a material"). Plain CSS
  backgrounds, no SVG filters: in software compositing they cost nothing measurable; on SwiftShader the wall textures
  are expensive (§5).
- **The rim** is one layer per portal: an SVG (per colour, `build.py`) of a glow, arcs, sparks and the crisp edge drawn
  on a circle, turned by a main-thread custom property (`--ra`) and squashed into the ellipse by `scaleY` after the turn,
  flickering (`--fo`). What made it cheap enough (each step measured): `will-change: transform` (otherwise the turning
  layer is re-rastered every frame: its raster scale under perspective changes as it turns); the image in a rule
  without `var()` (through a `var()` every restyle parses the `url()` again and repaints); one layer, glow included
  (each 3D layer is drawn per pixel in software compositing, transparent parts too); no mask or blend mode (render
  surfaces redrawn per frame).
- **A portal's birth.** `PAn`/`PBn` flip on each shot of that portal (LF, gated on `psa`/`psb`, one live pass); `.pA`/
  `.pB` get `--np` and their parts pick one of two identical animation names with `if(style(--np: 1): …1; else: …0)`, so
  every shot restarts them. The portal opens from a point: the rim scales up from 0 and the window grows as a
  `clip-path` ellipse, only while it opens (`animation-fill-mode: backwards`); scaling the window would re-raster every
  layer of the room inside it on every frame. The ripple, `.rip` (eye's view only), is a backdrop filter:
  `backdrop-filter: url(#warp)`, an `feDisplacementMap` (scale 220) of a radial wave packet (`build.py` draws the map
  as a PNG), on an element 5× the portal in its plane that grows from 0.3 to 1 over 0.3 s and snaps back to 0.22 in 0.15 s; it bends the wall, floor edge and skirting close around the portal. Chrome applies the
  displacement over the element's box on the screen, not exactly its ellipse, which a short wave hides.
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

Platforms and jumping (2026-11-29): walking measured against main's build with `tools/walkcost.js` through
`../shared/js/ab.js`, interleaved, unleased, load average 5–9. With a plane group per platform face (19 per body) walking
cost 1.18× main (IQR 1.08–1.28), and 1.03× with the platforms left out of the solver: the groups were ~8 points. With one
group per platform (4 per body), 1.11× (10 rounds, IQR 0.90–1.24: a noisy machine). The page is 1.8 MB (1.5 on main).

**The presentation pass** (window and disc supersampling, textures, the turning rim, the birth ripple), measured as the
distance 1 s of Space walks (the whole pipeline's throughput: `experiments/walkab.js`, interleaved, unleased, load
6–12 from other sessions), against main's page:
- Software compositing (the harness's `--disable-gpu`): the rim costs roughly a fifth of the walk's speed (e.g. 158 vs
  239 with the rim still and without sparks; noisy, ±30). Textures, the discs' and the windows' supersampling were
  within the noise at normal distances. Any layer that changes every frame costs a full redraw in software (main
  draws no compositor frame while nothing moves; with a turning rim every frame is drawn, 25–40 ms each at 1280×720).
  Near a portal a window's supersampling adds a pass up to screen size (the reason for `WMAX` 4).
- SwiftShader (GPU compositing on the CPU: `SWS=1`): textured walls are expensive (the GPU process is the bottleneck;
  textures alone −25%), and the whole set fell to a fifth of main's walk. Main itself walks at half real time there.
- `make smoke` under that load fails walk and Space (on main too) and "through" (the player falling through a floor
  portal; main passed it at the same load): `experiments/throughab.js` runs that check alone per variant. Not measured
  on a real GPU (none on this machine).

## 6. Limits

- Chrome only: `if()`, `scroll-initial-target`, typed arithmetic. Firefox and Safari aren't attempted.
- The room is six planes and the platforms are axis-aligned blocks (finite planes): no slopes, no inner walls, nothing
  that moves. Portals go on the room's six surfaces, not on platforms. A body balanced past a platform's edge (its
  centre off the top) falls: the top only holds centres over it.
- One mouse button: the tractor's pick and launch are one click each; there's no gentle drop (switch guns to drop).
- No portal recursion; nothing but bodies interacts across a portal (contacts don't reach through it).
- Keyboard: no letter or number key can be read (see §2). Two arrows can't be held at once (only the last pressed
  repeats; there's no keyup in CSS), a tap moves ~85 units (the latch can't tell it from a hold for 0.65 s), and an
  arrow stops ~0.25 s after its release, so stopping on a small spot takes care. Enter stops a held arrow's repeats:
  after a running jump, press the arrow again. A repeat delay longer than ~0.6 s shows as a short slowdown. Page Up/Down
  scroll too (they walk); Home/End jump the scroll.
- The wheel: 300 slots each way from the start (300 notches more down than up and the wheel stops stepping). A
  trackpad's flick snaps to one slot.
- Mouse: no pointer lock, so the look is the pointer's position (and the edge band); the look snaps to the centre
  when the pointer leaves the window, and tips down while you point at the weapon bar. The look moves in 10 px
  hover cells, eased.
- Touch (§2 "Touch"): a pad sees a finger only while it moves: a perfectly still thumb fades out within 0.35 s (the
  look pad 0.24 s), and a lifted one walks or turns on for that fade. Taps (fire where tapped, the tool bar) work only with no
  other finger down. A landing measures one coordinate; the other waits for the first move. The fade times are a guess until jitter.html has numbers from a phone.
