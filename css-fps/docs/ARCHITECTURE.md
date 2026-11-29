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
- **The mouse.** CSS has no pointer lock, so the cursor stays visible and is the aim: css-physics's grid of hover cells
  gives `--sx/--sy` (view px from the centre), and the aim ray `RD` is the camera-space direction (sx, sy, −PERSP)
  turned by the pitch and the yaw. The view turns only in the screen's outer zones (`ZX` = 120 view px at the left and
  right, `ZY` = 70 at the top and bottom): `#LT` turns `YT` up to `SPIN` (2.4 rad/s) at the edge, and `ptd` tilts the
  pitch `PT` (a register written from LF, between `PMIN` and `PMAX`: 55° down, 40° up) up to `PSPIN` (1.2 rad/s), each
  ramping up across its zone. So the cursor goes back to the middle to stop, and leaving the window stops a turn
  without moving the view (the hover drops; it used to snap the look to the centre). Build.py tags the zones' cells
  (`zl zr zt zb`) and ui.css gives them resize cursors, the rest a crosshair. The weapon bar sits in the bottom zone:
  pointing at it doesn't tilt (`--nz`, `#app:has(.gr .q:hover)`). The bar is part of the grid (cells tagged
  `q0 q1 q2 qr` by build.py), so pointing at it keeps the hover. Walking and strafing follow the view's yaw (`yt`). The
  camera is two elements: `.look` (the pitch, `PT`) around `.cam` (`YT + YP` and the eye); both pass the eye down with
  explicit `inherit`. (Until 2026-11-29 the look followed the pointer, ±69° across, with an edge band to keep turning:
  moving the mouse to turn took it off the screen.)
- **Press:** `#app:has(.gr:active)` gives `--att` (not on the bar's cells).
- **The press edge** `pe = att × (1 − AP)`: `AP` takes `att` on live passes only (written from `#LT`), so the first
  live pass of a press acts once (pick, launch or portal shot).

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
- Mouse: no pointer lock, so the view turns only while the cursor is in a zone at the screen's edge (no flicks), at
  most 2.4 rad/s; the aim moves in 10 px hover cells.
