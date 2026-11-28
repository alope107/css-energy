# How riftlab.css works

A first-person physics sandbox in one static page with no script: walk a room, carry and launch its boxes and balls
with a tractor gun, and open two portals with a rift gun that bodies (and you) pass through. `src/gen.py` generates
the engine (CSS + markup), `src/build.py` wraps it with `src/page.html` and `src/ui.css`.

## 1. What comes from where

| Part | Source |
|---|---|
| State in layout, read back through view timelines (registers), the clock and time bank, two steps per frame | css-physics, unchanged (`../../css-physics/docs/ARCHITECTURE.md` §1) |
| The solver: predict, broadphase, box/box SAT, sphere/box, the Gauss–Seidel batches, split impulse, friction, sleeping, digests, owner-named gates | css-physics `gen3d.py`, copied: the narrowphase, solve, inliner, inheritance and shared-name passes are its code byte for byte (marked `==== from css-physics` in `gen.py`); `simp.py` is imported from `../css-physics/src` |
| Pointer from hovered grid cells, the press as `:active`, the pick ray cast (sphere and box slab tests), the hold blocks per body, the body renderer (pose props, explicit inherit, face lighting) | css-physics |
| Decoding a small integer code with one `if()` (a portal's surface into its frame, quaternion and yaw: `decode()` in `gen.py`) | js-minus-js's instruction classes, which pick results with `if()` on `--op` |
| An input edge latched in a register and consumed on the first live pass (`AP`, `WK`, `WP`) | the frame-locked registers of js-minus-js's editor scan (`--rbtp`, `--rbsc`) and css-physics's `GI` latch |
| Arrow keys as root scrolling, the player body, the FPS camera, the tractor and rift guns, portal holes and teleports, the portal windows | new here |

## 2. Input

- **Arrow keys scroll the document.** The page is a `20,001,600 px` square scroller with the game `position: fixed`
  over it; `#origin` (`scroll-initial-target: nearest`) starts it at the middle. Two scroll-driven animations on `.ptr`
  are sawtooths: `--yaw` (0 to 2π every `YP` = 3,600 px of horizontal scroll: ← →) and `--wk` (0 to `WKP` = 400 every
  400 px of vertical scroll: ↑ ↓; the wheel walks too). A sawtooth keeps the value small, so `var()`'s 6 significant
  digits keep 1e-4 px. Held arrows scroll about 1,240 px/s in Chrome (2.2 rad/s, ~260 units/s).
- **Walking is a delta.** Each live step consumes `wrap(wk − WK)` (the register `WK` keeps what was consumed; it only
  advances on live passes, so no scroll is lost on a skipped step). Turning needs no state: the camera's yaw is
  `--yaw + YO`, where `YO` is what the portals turned you by.
- **Pointer and press:** css-physics's grid of hover cells gives `--sx/--sy` (view px from the centre), and
  `#app:has(.gr:active)` gives `--att`.
- **The press edge** `pe = att × (1 − AP)`: `AP` takes `att` on live passes only, so the first live pass of a press
  acts once (pick, launch or portal shot) however many passes the press lasts.
- **Weapons and reset** are plain `<b>` elements, not radios or buttons: clicking a focusable control would take
  the keyboard focus, and the arrow keys would then move it instead of scrolling. `:active` on a slot sets `--wsel`
  (index + 1), latched into the register `WP`.

## 3. The engine (what changed from css-physics)

- **The player is body 0**, a sphere (r 22, four times the density, never asleep: `--aw0: 1`). Its predicted
  velocity eases toward the walking velocity (`ws` along the facing: two steps per frame, and the second sees no new
  scroll, so easing halves the ripple and keeps the per-frame sum exact); faster than walking (a portal exit) it keeps
  its momentum and steers only 2% per step until it has slowed. Its spin is zeroed: it never rolls.
- **The eye** is the player's centre raised by `EYE` (50); the aim ray `RD` is the pointer's camera-space direction
  `(sx, sy, −PERSP)` rotated back by the pitch and the yaw (`gen.py` "the eye and the aim ray").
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
  two frames). Same for B to A. For the player, `YO` turns too: wall to wall by the walls' yaw difference, out of a
  wall after the floor or ceiling to face out of it, into the floor or ceiling unchanged.
- **Globals** `GI AP WP WK YO PA* PB*` are registers written from LF (`NGI`, …), reset by `--rst` to `#INI`'s start
  state. Gravity is fixed; css-physics's shake, gravity switch, touch input and Firefox/WebKit fallbacks are gone.

## 4. Rendering

- `.view` animates the eye (`X0 Y0 Z0`), `YO`, the portals, the weapon and `GI` from the registers' timelines.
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
- **HUD.** The gun, the weapon bar and the portal pips are drawn inside `.view` (they read the weapon and the
  portals there); the clickable slots are page elements laid over the bar; the tractor beam hangs off `#L0`, which
  has the held body projected onto the screen (`Ngsx`, `Ngsy`).

## 5. Cost

Headless Chromium 153 (`node tools/cost.js out/riftlab.html`), 2026-11-28, on a loaded machine (load average ~6;
not interleaved, unleased: read as rough):

| | style per pass | per frame | rAF |
|---|---|---|---|
| idle (everything asleep but the standing player) | 0.3 ms | 0.3 ms | 61 fps |
| walking | 5.7 ms | 12 ms | 59 fps |
| turning | 4.0 ms | 7 ms | 61 fps |

While walking, about 3 ms of a pass is the solver (the view hidden), the rest the three scene copies. Before the
explicit-inherit change above a walking pass was 9.7 ms (223 elements restyled per pass, now 131, of which 62 are
register cells: `node tools/restyled.js`).

## 6. Limits

- Chrome only: `if()`, `scroll-initial-target`, typed arithmetic. Firefox and Safari aren't attempted.
- The room is css-physics's tray: six planes, no inner walls. Portals go on any of them.
- One mouse button: the tractor's pick and launch are one click each; there's no gentle drop (switch guns to drop).
- The aim is quantised to the 10 px hover cells, as css-physics's grab is.
- No portal recursion; nothing but bodies interacts across a portal (contacts don't reach through it).
- Chrome restores the scroll position on reload (expected, not checked): the view would start turned, and the first
  step walk up to ±42 units (a delta is read modulo `WKP`).
- Space and Page Up/Down scroll too (they walk). Home/End jump the scroll: the walk delta wraps (one step of up to
  ±42 units), the turn jumps, and walking stops at that end of the scroll range.
