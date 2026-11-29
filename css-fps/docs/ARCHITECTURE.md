# How riftlab.css works

A first-person physics sandbox in one static page with no script: walk a room, carry and launch its boxes and balls
with a tractor gun, and open two portals with a rift gun that bodies (and you) pass through. `src/gen.py` generates
the engine (CSS + markup), `src/build.py` wraps it with `src/page.html` and `src/ui.css`.

## 1. What comes from where

| Part | Source |
|---|---|
| State in layout, read back through view timelines (registers), the clock and time bank, two steps per frame | css-physics, unchanged (`../../css-physics/docs/ARCHITECTURE.md` §1) |
| The solver: predict, broadphase, box/box SAT, sphere/box, the Gauss–Seidel batches, split impulse, friction, sleeping, digests, owner-named gates | css-physics's `src/rigid3d.py`, the module its `gen3d.py` runs too: `gen.py` builds the model and calls the stages (`broadphase` with a `plane_mask` hook for the portal holes, `ray_cast` with the player skipped, `contacts`, `final_state`, `optimize`) and the emit/render helpers; `rigid3d.css` has the page CSS both use, `simp.py` the calc() simplifier |
| Pointer from hovered grid cells, the press as `:active`, the pick ray cast (sphere and box slab tests), the hold blocks per body, the body renderer (pose props, explicit inherit, face lighting) | css-physics |
| Decoding a small integer code with one `if()` (a portal's surface into its frame, quaternion and yaw: `decode()` in `gen.py`) | js-minus-js's instruction classes, which pick results with `if()` on `--op` |
| An input edge latched in a register and consumed on the first live pass (`AP`, `WK`, `WP`) | the frame-locked registers of js-minus-js's editor scan (`--rbtp`, `--rbsc`) and css-physics's `GI` latch |
| Arrow keys as root scrolling, the player body, the FPS camera, the tractor and rift guns, portal holes and teleports, the portal windows | new here |

## 2. Input

What a held key can show CSS (probed in Chrome 153, `experiments/keyactive.js`; Blink's source for accesskey):

| Source | What CSS sees | Held state? |
|---|---|---|
| Arrow keys, wheel, Space/PgUp/PgDn on the document | the root scroller moves (scroll timelines) | no: one 40 px smooth scroll per keydown (~150 ms), then nothing for the OS's repeat delay (250–600 ms), then repeats; only the last key pressed repeats |
| accesskey (Alt+key; Ctrl+Option on a Mac) | the element is focused and gets one synthetic click per keydown (`KeyboardEventManager::HandleAccessKey` → `DispatchSimulatedClick`) | no, and it needs a modifier |
| **Space on a focused button, checkbox or summary** | **`:active` from keydown to keyup, through the autorepeats** | **yes: the only one** |
| any other key on any focused element | nothing | — |

So:

- **Space walks, exactly.** `#app` is the page's one `<button>` (`autofocus`; a click anywhere in it focuses it
  again; weapons and reset are plain elements inside it). Space holds it `:active` while no descendant is (a mouse
  press makes the pressed element and its ancestors `:active`): `--kbw: 1`. Space being a real hold, it combines with
  an arrow: Space, then ← or →, walks diagonally (the arrow pressed second is the one that repeats).
- **The arrow keys are latched.** Two scroll-driven sawtooths on `.ptr` read the scroll (`--wk`: 0–400 per 400 px
  vertically; `--yaw`: 0–2π per 3,600 px horizontally); on `#LT`, where the clock is, each axis keeps a latch in
  registers (`K`: the scroll seen, `S`: the direction, `L`: the last pass the scroll moved, `R`: the run's start,
  written from `#LT` like the clock's). A run of scrolling sets the direction at once. A run shorter than `RUNMIN`
  (0.25 s) is a lone press that may become a hold: kept until `BRIDGE` (0.65 s) after it started, which covers the
  repeat delay; once repeats keep the scroll moving the latch lets go `RELEASE` (0.06 s) after it stops (Chrome's
  smooth scroll adds ~0.15 s). Speed is full once repeats confirm the hold; before that it is capped at 0.6, so a
  tap, which can't be told from the start of a hold for 0.65 s, moves ~85 units. `--fW` (↑ ↓: walk) and `--fX`
  (← →: strafe), −1…1, are the commands. (Turning with the arrows felt worse than walking: a tap turned 11° and the
  speed changed when the repeats began. The mouse turns now.) Measured with a
  keyboard-like 500 ms repeat delay (`tools/keys.js`): motion from 40–70 ms after the keydown, no pause, stops
  ~250 ms after the keyup; Space stops ~40 ms after it.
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
- **The press edge** `pe = att × (1 − AP)`: `AP` takes `att` on live passes only (written from `#LT`), so the first
  live pass of a press acts once (pick, launch or portal shot).
- **Weapons and reset** are grid cells, not radios or buttons: those would take the focus, and the arrow keys would
  then move it (and Space would hold it instead of the page). `:active` on a tile's cell sets `--wsel`, latched in `WP`.

## 3. The engine (what changed from css-physics)

- **The player is body 0**, a sphere (r 22, four times the density). It sleeps like any body, and walking wakes it
  (its `aw` adds the walk latch, read on `#LS` as `SWl`, and Space). Its predicted velocity eases toward
  `--fW × WALKV` along the facing; faster than walking (a portal exit) it keeps its momentum and steers only 2% per
  step until it has slowed. Its spin is zeroed: it never rolls.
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
- **Globals** `GI WP YP PA* PB*` are registers written from LF (`NGI`, …); the clock, the latches, `AP` and `YT`
  from `#LT`. `--rst` resets them to `#INI`'s start state. Gravity is fixed; css-physics's shake, gravity switch, touch input and Firefox/WebKit fallbacks are gone.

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
  scroll and pointer inputs for its subtree.
- **Sharp windows up close.** A window is a render surface (`overflow: hidden` around 3D content), and Chrome rasters a
  surface whose path to the screen has perspective at the device scale, whatever its size on the screen
  (`cc::EffectTree::UpdateSurfaceContentsScale`: `ComputeTransform2dScaleComponents` falls back under perspective).
  The window's texture was its 100×160 layout size, magnified ~14× at 40 units. So the window is laid out `K` times
  its size and scaled back (`scale(1/K)`; perspective, perspective-origin and `.vc`'s map times `K`: `scale3d(K, K, K)`, since the perspective
  distance scales too, a `scale(K)` left depth unscaled and moved the view at every step of `K`): `K` = `WSS` ×
  PERSP × the view's scale on the page / the eye's distance to the portal's rectangle, rounded, 1…`WMAX` (`gen.py`:
  0.6 and 4). A higher cap was sharper but, in software compositing, a screen-sized surface per frame near a portal
  stalled the player at a floor portal. The spheres' discs are laid out `DSS` (3) times their size for the same reason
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
  as a PNG), on an element 5× the portal in its plane that grows from 0.3 to 1 over 0.6 s and snaps back to 0.22 in 0.3 s; it bends the wall, floor edge and skirting close around the portal. Chrome applies the
  displacement over the element's box on the screen, not exactly its ellipse, which a short wave hides.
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
- The room is css-physics's tray: six planes, no inner walls. Portals go on any of them.
- One mouse button: the tractor's pick and launch are one click each; there's no gentle drop (switch guns to drop).
- No portal recursion; nothing but bodies interacts across a portal (contacts don't reach through it).
- Keyboard: two arrows can't be held at once (only the last pressed repeats; there's no keyup in CSS), a tap
  moves ~85 units (the latch can't tell it from a hold for 0.65 s), and an arrow stops ~0.25 s after its release.
  Space is exact but only walks forward. An arrow pressed before Space stops repeating, so its latch lets go: press
  Space first. A repeat delay longer than ~0.6 s shows as a short slowdown. The letter keys can't be read without a
  focused text field, which would take Space's hold away.
- Mouse: no pointer lock, so the look is the pointer's position (and the edge band); the look snaps to the centre
  when the pointer leaves the window, and tips down while you point at the weapon bar. The look moves in 10 px
  hover cells, eased.
- Page Up/Down and the wheel scroll too (they walk). Home/End jump the scroll; walking stops at that end of the
  scroll range (20 million px, hours of walking).
