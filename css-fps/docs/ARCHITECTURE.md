# How { Cascade } works

A first-person physics sandbox in one static page with no script: walk around a room with platforms at
several heights, carry and launch its boxes and balls with a tractor gun, and open two portals with a rift gun that bodies (and you) pass through. `src/gen.py` generates
the engine (CSS + markup), `src/build.py` wraps it with `src/page.html` and `src/ui.css`.

## 1. What comes from where

| Part | Source |
|---|---|
| State in layout, read back through view timelines (registers), the clock and time bank, two passes per frame | css-physics (`../../css-physics/docs/ARCHITECTURE.md` §1), its lock too (§3 "What each pass computes") |
| The solver: predict, broadphase, box/box SAT, sphere/box, the Gauss–Seidel batches, split impulse, friction, sleeping, digests, owner-named gates | css-physics's `src/rigid3d.py`, the module its `gen3d.py` runs too: `gen.py` builds the model and calls the stages (`broadphase` with a `plane_mask` hook for the portal holes, `contacts`, `final_state`, `lower_model`; solver/ray.py's `ray_cast` with the player skipped) and the emit/render helpers, all on cssgraph (`shared/py/cssgraph/`), as `gen.py`'s own values are; `rigid3d.css` has the page CSS both use |
| Pointer from hovered grid cells, the press as `:active`, the pick ray cast (sphere and box slab tests), the hold blocks per body, the body renderer (pose props, explicit inherit, face lighting) | css-physics |
| Decoding a small integer code with one `if()` (a portal's surface into its frame and quaternion: `decode()` in `gen.py`) | js-minus-js's instruction classes, which pick results with `if()` on `--op` |
| An input edge latched in a register and consumed on the first live pass (`AP`, `QS`, `WS`, `WP`) | the frame-locked registers of js-minus-js's editor scan (`--rbtp`, `--rbsc`) and css-physics's `GI` latch |
| The platforms' baked shadows and ambient occlusion (`src/bake.py`) | new here |
| Arrow keys as root scrolling, the gun wheel, the player body, platforms as finite planes, the FPS camera, the tractor and rift guns, portal holes and teleports, the portal windows | new here |

## 2. Input

What a key can show CSS (probed in Chrome 153, and Blink's source):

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

Tried and dropped: a hidden text field inside the button kept Space's hold and read every key through a font whose
GSUB made the field's width the parity of each key's presses (after js-minus-js's readback font), but macOS's
press-and-hold turns a held A, S or E into the accent menu in any text field, and a password field (no accent menu)
shows CSS only a count and one bit per press. A link inside the button kept Space's hold through Enter, but with a link
focused Space's keypress scrolls the page a screen at a time. So the page's focus is the button, and the controls are
what a button and the mouse can show:

- **Space does nothing** (there's no jump: a platform's top is reached through the portals, from a ceiling portal over
  it). Its hold still reaches CSS (`#app:active`), and its release clicks the button, which
  toggles `#jp` like Enter: so Space's and the pointer's press are `--kbh` and `--mph` on `#LC` (§3: a flag on `#app` restyled
  the whole page), held 0.12 s and 0.3 s past the release by a delayed transition back to 0 (none on the way up), and a
  popover flip while either is held is no gun step. (`#LT` reads the keys on live passes only: on a slow page a short press fell between two of
  them, and its release's click passed for Enter.)
- **↑ ↓ are latched.** A scroll-driven sawtooth on `#LC` reads the root scroll (`--wk`: 0–400 per 3600 px
  vertically); on `#LT`, below it, a latch keeps it in registers (`K`: the scroll seen, `S`: the direction, `L`: the last pass the scroll moved, `R`: the run's start). A
  run of scrolling sets the direction at once. A run shorter than `RUNMIN` (0.25 s) is a lone press that may become a
  hold: kept until `BRIDGE` (0.65 s) after it started, which covers the repeat delay; once repeats keep the scroll
  moving the latch lets go when it has stood still for `RELEASE` (0.06 s) and for three frames (67 ms at 60 fps, 100 at 30, 250 at 12;
  Chrome's smooth scroll adds ~0.15 s). Speed is full once
  repeats confirm the hold; before that it is capped at 0.6, so a tap moves ~85 units. `--fW` (↑ ↓: walk), −1…1.
  **← → strafe** (`--fX`): a latch of their own on the root's inline scroll (`--yaw`, a sawtooth of `YP` px per
  2π, from the scroller's left/right). Only the last arrow pressed repeats, so the
  OS gives no diagonals: a second arrow ends the first's repeats and its latch lets go. The scroll starts at the
  middle of its range (`#origin`), a whole number of periods, so both read 0 there (`K`'s range goes a unit past both
  ends of the period: at 400 sharp, the end of the range, its read-back was a finished animation and stuck there while
  the held arrow scrolled on, and half a period later the latch saw the other arrow: ~10 steps backwards); that holds only while the range
  times the screen's scale (`devicePixelRatio`, zoom included) stays under Chrome's 2^25 px clamp on a length: `SROWS` in
  gen.py keeps it so up to 6x (±2,793,600 px). At ±10,000,800 px a 2x screen cut the range, and the player stepped back
  and to the right at load (smoke's `scale`). Measured with a keyboard-like 500 ms repeat delay (`tools/keys.js`): motion from 40–70 ms after
  the keydown, no pause, stops ~250 ms after the keyup.
  **A latch takes the scroll since the last pass for the shorter way round its period**, so a held arrow may scroll up to half of one in a
  frame: 1800 px, 45 repeats. Until 2026-12-24 `--wk`'s period was 400 px in Chrome (1600 in Firefox): at 30 repeats of 40 px a
  second, a frame of 170 ms with ↑ or ↓ held turned the walk round, and below ~6 fps it went to and fro (seen in smoke's `walk live`
  on a loaded machine; `slow` checks it at 4 fps).
  **A slow frame can come without a scroll though the arrow is down**: Chrome's smooth scroll under a repeating key stands still in some,
  mostly one, sometimes two or three in a row. Until 2026-12-24 one frame longer than `RELEASE` was enough to let go: the walk
  fell to a third of its speed and took up to 0.65 s to be back, in 10 of 30 held arrows at 84 ms a frame and 3 of 18 at 45. With three
  frames (`TF`: the time of the frame before the last) it's 3 of 60 and 0 of 42, each a scroll that stood still for 0.4 s or more. The price: below
  16 fps the player stops up to two frames later. (`slow` again, at 12 fps and on uneven frames.)
- **The clock runs from 1 to 101 s** (`--now`, `CLOCK` in gen.py). From 0, its values below 1 had six decimals, finer than a register
  keeps (1/64 px: 1.6 µs), so a time just written (`TP`, the latch's `L` and `R`) could read back a hair later than
  now, and the seconds since it, mod 100, were 100. In a page's first second, and in the first of every 100, the latch
  then let an arrow go at once (it moved again when the keyboard repeated it) and the pass after a step took 100 s for
  elapsed and stepped again, up to twice the speed (until 2026-12-23). Which loads it hit is the phase of the clock against the
  frames: on whole 0.1 ms never, so the checks' issued frames start it 16 us off (`../../shared/js/pump.js`). The solver's
  clock now takes a time a hair ahead for none passed (`solver/clock.py`), and so do the latches (`after` in gen.py): Firefox keeps a
  length to 1/60 px, and a second style pass in one of its frames (a harness reading a style is enough) let a held arrow go for a moment.
- **Enter is the next gun.** `#app` has `popovertarget` (`#jp`, a hidden manual popover): Enter clicks it, the
  popover toggles (`--jt`), and a flip since the last live pass is the next gun, unless Space or the pointer is down or
  was within 0.12 or 0.3 s (`--kbh`, `--mph`: their release clicks the button too). Enter's click also resets the button's
  `:active` (it ends a held Space). `QS` on `#LT` keeps the popover and the gun wheel's slot as last seen
  (popover + 2 × (slot + 1)).
- **The wheel steps the guns** too. The grid sits sticky (after the slots, held at the bottom, so the slots start at 0) in
  a scroller of its own (`.gw`) with 600 snapped slots of 120 px, so the wheel over the game scrolls that, one slot a
  notch (`scroll-snap-stop: always`), never the page; it starts at the middle slot. `--gw` is its scroll as a sawtooth,
  0–3 per three slots; `QS` keeps the slot seen (1 + it; 0 until the first live pass, which is no step).
  The page arrives in parts (a slow network, a loaded machine's parser yielding), so the wheel can be laid out with
  only some of its slots: `--gw`'s period is the scroll range over 200, and as the rest came in it changed under a
  still scroll, which read as wheel steps (the gun changed at load), and the start was clamped to the slots there
  were. `.ext` (before the slots) gives the scroller its whole range from the start and `.mid` is a snap area itself;
  smoke's `load` check stops the parser inside the slots (`lib.js` `openParts`). Down is the
  next gun, up the previous. `--wsk` = the gun + 1 on the live pass that sees a step (wheel or Enter). The weapon bar
  only shows the gun: its tiles aren't buttons (a click there fires, like anywhere).
- **The mouse.** CSS has no pointer lock, so the cursor stays visible and is the aim: css-physics's grid of hover cells
  gives `--sx/--sy` (view px from the centre), and the aim ray `RD` is the camera-space direction (sx, sy, −PERSP)
  turned by the pitch and the yaw. The view turns everywhere but a dead zone in the middle, 160 × 100 view px: the zones
  are `ZX` = 400 view px at the left and right and `ZY` = 220 at the top and bottom: `#LT` turns `YT` up to `SPIN` (2.4 rad/s) at the edge, and `ptd` tilts the
  pitch `PT` (a register written from LF, between `PMIN` and `PMAX`: 75° down, low enough to put a floor portal under your feet, 40° up) up to `PSPIN` (1.2 rad/s), each
  ramping up from 0 at the dead zone's edge, so near the middle it turns slowly. The cursor goes back to the middle to stop, and leaving the window stops a turn
  without moving the view (the hover drops). Build.py tags the cells
  in the zones' outer band, where turning is fast (120 and 70 px: `zl zr zt zb`), and ui.css gives those resize cursors,
  the rest a crosshair. Reset sits in the bottom zone: pointing at it doesn't tilt (`--nz` on `#LC`, by `#app:has(.gr .q:hover)`);
  it is part of the grid (cells tagged `qr` by build.py), so pointing at it keeps the hover. Walking and strafing follow the view's yaw (`yt`). The
  camera is two elements: `.look` (the pitch, `PT`) around `.cam` (`YT + YP` and the eye); both pass the eye down with
  explicit `inherit`.
- **Press:** `#app:has(.gr:active)` gives `#LS` `--att` (not on reset's cells).
- **The press edge** `pe = att × (1 − AP)`: `AP` takes `att` on live passes only (written from `#LT`), so the first
  live pass of a press acts once (pick, launch or portal shot).

### Touch

`src/sticks.py`; how a finger is read is in `../shared/py/fingers.py` (its docstring has the mechanism), which css-physics
uses too. Two sticks that spring back when let go (the left walks and strafes,
the right turns and looks up and down), fire, swap, the tool bar's tiles, and taps on the view, each with a finger of
its own: what one finger does never reaches another's control, so all of these work with both thumbs down (the quality
picker, plain radio buttons, needs them off: a click is a gesture). A stick doesn't push within 8 px of its middle and
pushes fully from 58; its disc is where the thumb is, up to the rim (64), and gold while it pushes; the thumb can go on
anywhere on the screen. The disc is 108 px wide (~17 mm) so that it shows around a thumb.

- **No gestures.** Chrome makes one gesture of all the fingers on the screen, so `:active`, `:hover` and scrolling can't
  tell two thumbs apart, and a scroll takes every finger's touches away (`pointercancel`). The pads before this one were
  built on a scroll and guessed a lift with a timer: they lost still thumbs. Here `touch-action` is `none` everywhere: no
  gesture starts, so none takes a touch away, and the moves aren't throttled.
- **Chrome's own limit.** On Android a finger that lands while no other is down must be seen by the page within 1 s, or
  Chrome cancels it and tells the page no finger's moves until all have lifted (`components/input/touch_timeout_handler.cc`;
  `touch-action: none` turns this off, but only once the page has answered that landing). CSS can't avoid it, and the game
  stays far from it: with the CPU 6 times slower (17 fps) a landing in play waits 0.18 s at most, 12 times (7 fps) 0.44 s,
  and just as the page appears 0.40 and 0.97 s. The emulator draws the game at about 1 fps and does hit it.
- **Is a finger down?** SMIL listens to each finger: `<set begin="pA.touchstart" end="pA.touchend+0.001s">` holds a class
  on an `<svg>` before `#app` while a finger is on `#pA`. A still thumb sends nothing and keeps it. (Without the 1 ms, a
  touch that comes and goes between two frames stays on for good: `../../bugs/chrome-smil-end-equals-begin.html`.)
- **Where is it?** A range input follows its own finger, also outside itself, but holds one number, and x and y must come
  from the same event. So its track is 4096 × 4096 device px long, laid down the screen at 1/4096 and sheared by a hair: the
  one number is y in whole px and x in the fraction. It's read back by the thumb's view timeline, once over the track (y)
  and 4096 times (x).
- **In pairs.** Everything pressable is two sensors that take turns, so a press is a bit that flips: it can't fall between
  two frames (two presses of one button between two frames count once). A thumb whose contact flickers lands on the other
  sensor and goes on.
- **One finger a stick.** A cover lies over a stick in use, with a hole that follows its thumb, so a palm or a second
  finger does nothing, and the same thumb can land again.
- **What goes with a landing is read in the same pass.** A latch moves a 2 px mark in a strip, and its place comes back
  with the sliders' (`cell()`), so the first pass of a touch never has the last touch's place. **A strip must reach past
  every value**: a read-back at the end of its range is a finished animation, and Chrome brings it back a frame late.
- **No dead spots.** Chrome looks a finger up with a box of 1 px, and in the sensors' far-away frame (12 million px, where
  32-bit floats are 1 px apart: that's what makes y whole) a box from exactly half a px could round to nothing: 1 landing
  in 500 fell through to the view. A nudge of 1/128 px leaves no such ties.
- **The address bar.** A phone's `100vh` counts it and the page doesn't, so held sideways the picture is taller than the
  page: it starts at the page's top and its foot is cut off. The view's and the tiles' sensors follow the picture
  (`max(0px, …)` in `.vs`), not the page's middle; fire and swap move down on a short page and the sticks' landing areas end
  below the tool bar (`clear` in `css()`). Desktop emulation has no address bar and shows none of this: `touch.js`'s
  `layout` and `addressbar` add one to `100vh` instead.

Checks: `tools/touch.js` (the game, on a phone's viewport); `experiments/touch/sticks.js` (the controls alone, on the page
`sticks-page.py` makes, at 12 device scales: errors under 2 device px, no dead spots) and `sticks-android.js` (that page in
Chromium on the Android emulator, with touches from the kernel; its `limit` measures Chrome's 1 s). By someone's own thumbs on
a real phone, every frame judged: `experiments/touch/sticks-hand.js` (`../shared/README.md#device-lab`).

## 3. The engine (what changed from css-physics)

- **The player is body 0**, a sphere (r 22, four times the density). It sleeps like any body, and walking wakes it
  (its `aw` adds the walk latches, read on `#LS` as `SWl`/`SXl`, and on touch the move stick, `THl`). Its predicted velocity eases toward
  `--fW × WALKV` along the facing; faster than walking (a portal exit) it keeps its momentum and steers only 2% per
  step until it has slowed. Its spin is zeroed: it never rolls.
- **On the ground or in the air.** `gnd` (L0, from the current state, so it needn't wait for this step's contacts): the
  player is on the floor, on a platform's top, or near a body below its centre while hardly moving up or down
  (standing on a box). In the air (a fall, a portal's exit) the velocity is kept, and the walk only steers it by
  `AIRC` (3%) per step. There's no jump.
- **Platforms** (`PLATS` in `gen.py`, the level's `lv-block` rules: `levels/*.css`, read by `src/level.py`, format in
  `levels/README.md`; the lab's: a step 60 high, a block 130, a ledge along the back wall at 220, an island at 170) are
  axis-aligned blocks. Walls between rooms are blocks too (a doorway: the two sides and a lintel). The solver doesn't test every body against every platform: each body has a few
  platform slots, plane groups `Pa`, `Pb`, … (`SLOTS`), filled per pass with the platforms it is near.
  - *Near* (`sl_near`, on `#LW`, above `#L0`, from the state read back on `#LS`, for awake bodies only): the body's
    centre within the block grown by its bounding radius + `NEARM` (30: more than a step's travel at the speeds bodies
    reach). `--sla<i>` is the highest-numbered platform it's near (1-based, 0 none), `--slb<i>` the highest below
    that, and so on: a term per platform in each slot's prop.
  - *The slot's contact* (`plat_contact`, given to the solver as `M.DYN`; `rigid3d.broadphase`/`contacts` take its normal
    and depth as props): `#L0` declares it from one rule per platform, `@container b<i> style(--sla<i>: k)`, with the
    platform's numbers written in. **The player's** (`plat_face`) is a face: the top while the body's centre is over it and above it (2 units of
    slack; or was as the step began: a fast fall), else the side it is furthest out past (an x side or a z side), while the centre is below the top, above
    the bottom (bottom − R), within the face's extent plus half the body's radius, and no more than `PDS` (30) inside;
    `plane_mask` switches the group off when neither holds. An empty slot declares nothing: its props are 0, the
    group off. So a body under a ledge passes up through it and lands on it (a one-way platform). The rules name the
    body's container (`#LW` carries `b<i>` while body i is awake), so an asleep body's are rejected by the name.
    With that rule a cube whose centre was past the edge fell 15–20 into the block, and was then shoved out sideways. So
    **a ball** (`plat_ball`) is held by the block's nearest point to its centre, a face, an edge or a corner alike (from below:
    sideways only), and **a box** (`plat_box`) by two boxes' separating axes, the block's sides and the box's own faces: the
    normal is the one they overlap least along, a face of the box where an edge or a corner of the block is under it. It is
    the top as long as the centre is over it, and nothing if two edges part them (`Narrowphase.edge_gap`: by up to 20 where
    every face says they touch). Where the block may hold it, the whole face or just the edge, cuts its support patch
    (`Narrowphase.within`), so a box half over the edge tips. The rest is a plane's solve. A cube can lean on a ledge and a
    wall for good, so a body keeps only the speed it moved by (`M.KEEPS`, css-physics's `solver/state.py`): with the push of the
    contact solved last as speed it crept along both and never slept. With all six bodies awake and falling onto the platforms
    a step evaluates 7% more declarations than before these and the solver's holds (1113 → 1188; not timed); asleep, none.
  - *How many slots*: per body, as many as platforms it can be near at once, the most blocks grown by its margin
    that overlap at one point (`NSL[i]`, computed at build; 2 in the lab: the step and the block; a stair of 60-deep
    steps needs 4, a doorway 3; the plank, R 70, more than the player). The build prints them; `NSLOT` is the most.
    Each slot is a plane group per body, so spread platforms out rather than
    packing them. A body's groups beyond its count don't exist (`M.DYN` returns None: `rigid3d.broadphase` skips them).
  - *Slot names* (a level with more than `ZMIN` = 8 blocks): each slot names its block for `#L0`: `--yn<s><i>` =
    `y<i><s><k>` (an `if()` over the block numbers, 0 first: nothing near is the usual case), in body i's container
    names on `#LW` (`--A<i>`), and `#L0`'s rule for block k in slot s is `@container y<i><s><k>`, a name test
    (~0.2 µs) instead of `b<i> style(--sl<s><i>: k)` (~1 µs while the body is awake). In `levels/rooms.css` with all
    bodies moving, `#LW` + `#L0` went from 41–43% of a pass to 37–41% (the mapping costs `#LW` most of what it saves
    `#L0`). The lab keeps the `style()` form.
  - *Not a grid*: testing only the blocks near a body's cell of a floor grid, picked by a nested `if()` on the cell,
    made `#LW` dearer (19–24% of a pass → 22–31%): Chrome substitutes every `var()` in every branch of an `if()`,
    taken or not, and each block's near test (3 `var()`s) sat in the branches of every cell it reaches. A grid would
    need the dispatch as container rules (a rule per cell and body) instead.
  - *Cost*: a platform is a term in each slot's near prop and a rule test per slot and body (cheap for asleep bodies),
    instead of a plane group per body (~50 props on `#L0` and rules on the solver's levels: walking ~8% dearer per 4
    platforms, all bodies moving ~2.5% per platform). The player's ground flag (`gnd`) reads
    the slots' tops (`zs<s>g0`). `tools/plats.js` checks bodies on and against every platform.
- **Portals on platforms.** The rift gun's ray is slab-tested against each platform (3 props each: the reciprocal of
  the ray's direction and the entry and exit planes' terms are computed once per axis, `piv`, `pro`, `pgn`, `pgf`;
  on the shot's pass only). If the nearest platform is nearer
  than the room's surface, the shot lands on it: on its top, if the ray enters through the top and the portal fits
  there (the step, the block and the island; not the ledge, 120 deep for a portal 160 long); anywhere else on a
  platform the shot is blocked (`pbk`): no portal, and the opening isn't replayed (`P?n` flips only on a shot that
  lands). A portal on a platform is a floor portal (surface 1) on its top, with `P?g` = the platform + 1 (0: the room).
  The room's on-surface flags `o?k` leave such a portal out, and the platform's slot gets the hole instead: its
  top doesn't hold a body whose centre is over the portal (`plat_hole`). In a portal's window, the face its far portal
  is on is hidden: a room wall (`s`, with `g` 0) or that platform's top (`.pq<k>t`).
- **Portals on walls inside the room** (a level's block with `--portal: 1`; `PSIDE_OF`, `PSURF`, `PBLK` in gen.py):
  its drawn sides at least a portal wide and tall take portals like the room's walls. A shot entering such a side
  (that axis's slab entry the latest, the ray going into it) lands there, centred on the hit and clamped to stay whole
  on the face; the portal's surface is the room wall facing the same way (3 faces +x, 4 −x, 5 +z, 6 −z) and `P?g` the
  block + 1. The bounds for sliding clear of the other portal are the face's (`plat()` by surface). The slot's hole is
  then on whichever face the slot is at (`plat_hole`: the face's normal is the portal's, the centre inside its ellipse
  in its own frame), and the window hides that face (`.pq<k><side>`). A portal on a block keeps its depth, `P?d`
  (written with the shot: the block's thickness there, at most `PDEEP`): a body crosses only within that far behind
  the plane, and the player's gravity band is that + its radius, so a body behind a 30-thick wall, in the next room,
  isn't in the portal (with `PDEEP`, 90, it was teleported through the wall). This also stops a floor portal on the
  lab's island (24 thick) from taking a body under the island. `tools/wallportal.js` checks the shots, the crossing
  and a box behind the wall.
- **What's behind a portal on a block, in the window.** A window's copy is placed so that the far portal's plane lies
  on the near one's: what's behind the far portal comes out in front of the window and covers it. Behind the room's
  surfaces there's nothing; behind a block's face there's the block, and the floor under a top, the next room behind a
  wall (the window showed a wall, or floor). So with the far portal on a block, the window hides that face and every
  drawn face wholly behind its plane (`BEHIND`, a list per face at build), and each body whose centre is behind the
  plane by more than its radius (`--bk` on the copies' wrappers, from the pose they already have). A face that
  crosses the plane (the floor and the room's walls, for a wall) stays: its part behind lies on its part in front.
  On the playtest page
  (RTB) the blocks are known only at runtime, so the same test runs per pass on each window copy's `.room`: a face's
  flag is 1 when its farthest point along the far portal's normal is within 0.5 of its plane and that portal is on a
  block (66 registered `--bh…` integers per copy, from the `--lb…` slot values; walking 0.99x, interleaved, unleased).
  `tools/playtest.js` checks it.
- **Runtime blocks: the playtest page** (`RTB=10` in gen.py, `make playtest`, `out/playtest.html`; deployed at `/playtest`). The
  lab's blocks are numbers written into the engine, so a pasted level's `#INI` can't move them. The playtest page has
  10 block slots whose geometry is read from `#INI` instead: the level editor's Level CSS sets `--iB<k>on`, the corners
  `--iB<k>x0` … `z1` (y up) and the portal flag `--iB<k>p` for every slot, and a rule on `#INI` turns them into
  inherited registered props, `--lbx<k>` … `--lbbot<k>` (centre, half extents, heights; an off slot is a small block
  2000 below the floor, so the physics needs no flag for it) and per-face codes `--lpt<k>`, `--lpx<k>`, `--lpz<k>`,
  `--lpu<k>` (0 off, 1 steel, 2 takes portals: a top a portal fits on, a side of a `--portal` block that's a portal
  wide and tall; `lpu`: the bottom is drawn when it's off the floor). `PLATS` becomes those props (cssgraph inputs)
  once the program exists, so every use (near tests, slot faces, the rift ray and fit, the shade, the spill light)
  reads them; what a build decided from the numbers is decided per pass or dropped: every body gets 3 slots
  (`RTB_SLOTS`), every top and side may take a portal (by its code), each face is drawn twice (steel and `.po`) and
  shown by its code, the portal fit's obstacle boxes carry a flag each, what's behind a portal on a block is
  worked out per pass (BEHIND, above), no face culling, and only the room is baked (`levels/playtest.baked.css`, no block shadows). The start level
  is `levels/playtest.css` (the editor's), and the bodies are the editor's fixed set. The level CSS box (`src/lcss.html`,
  `lcss.css`: a `<style contenteditable="plaintext-only">` the page applies) is on this page only, on a start screen
  that holds reset (`--rst`) until **play**, so the paste shows behind it at once and the game starts from it. Cost: §5.
  Bodies taken out: the editor writes `--iO<i>on: 0` for a body it removed (every other body `1`), and the body's
  start state parked outside the room (150 past two walls, 100 up, asleep). A rule on `#INI` makes it `--lof<i>: 1`,
  an inherited registered prop the engine reads as a cssgraph input. solver/flags.py's `read_back(off=…)` then zeroes
  its `aw`, `nr` and `mf`, so the body never steps and never wakes a neighbour (reset and the rift shot's wake
  included). The tractor's ray casts give it a miss, and `@container style(--lof<i>: 1)` hides its wrappers
  (`!important`: the portal windows' copies set `display` by `--bk`). Only RTB builds have any of it.
- **Which faces take portals is drawn**: `.po` on a block face that takes them (`ui.css`): light concrete panels like
  the room's walls, floor and ceiling; the rest is dark steel.
- **Portals stay whole.** A portal is clamped to stay whole on its surface: a wall portal at most touches the floor (the
  player's centre fits within ±34 of the portal's middle).
  **Snapped to the ground**: a wall portal whose bottom lands within `PSNAP` (48) above the floor snaps
  down onto it (`phy`); on a block's side, onto the floor if the block stands on it; on a wall over a platform against
  it (the ledge), onto its top (`psn`, `psy`, before the slide below). The player passes a wall portal only with its
  centre (22 up) inside the hole, so a lip of 22 or more stops it for good, and even 10 leaves ±26 to aim for (smoke's
  `snap`: floor to ledge through two snapped portals). Where a
  platform stands on the surface hit (the step and the block on the floor, the ledge on the back wall: `OBST`), the
  portal slides to the nearest edge of the platform's footprint grown by the portal's half-size, in two rounds: each
  finds the first footprint the centre is in (`poj<r>`, a term per footprint) and slides out of it, its bounds looked
  up by `if(style(--poj<r>: j))` (`po<r>…`); if it then still
  overlaps one (the step and the block are 50 apart) or has left its surface, the shot is blocked (`prf`, into
  `pbk`: nothing moves, no opening replayed). A portal on a block's face (a top, or a side that takes portals) is kept
  clear the same way of the blocks against that face (a block standing on the top, the step against a wall's side;
  `block_obstacles`, `BOBST`: the blocks against a portal face, worked out at build, none in the lab; on the playtest
  page every slot, its touch tested per pass): on a side, a portal whose bottom lands within `PSNAP` above such a
  block's top rests on it (`pks`); then two rounds out of any such block's grown footprint (`pkj<r>`); still over one, or
  off the face, the shot is blocked (`pkk`). Each block's grown footprint is a prop (`pkg<j>…`), the touch folded in as
  an empty box: inlined, the pass was ~60 KB of calc and walking with a rift gun on the playtest page 1.12x; now
  1.03x (1.02x without it; 12 interleaved rounds, unleased). Without it a portal on a wall's side overlapped the step
  against it, and the player walking out of it was sent between the two portals for good. Then the other portal: on the same surface (and platform) two portals
  overlap while their centres are less than 2 apart in half-axes (PW along t, PH along b). The new one is pushed straight
  away from the other until they touch (`RSEP` 2.02), clamped to its surface; if the clamp on one axis brought it back
  (low on a wall, the push down meets the floor), it slides along the other axis instead, to the side: the aim's way,
  or the other way if that leaves the surface (a narrow block side with the other portal on the floor); if it still overlaps,
  or now overlaps a platform (or a block against the face), the shot is blocked (`pob`, into `pbk`). `tools/apart.js` shoots onto the
  other portal's middle, just below it, and onto a floor portal.
  **Clear of inside corners** (`PMARG`, 2): a portal's edge stays 2 from a surface it meets at an inside corner (the
  room's walls and ceiling; a block standing against its surface), not the floor under a wall portal nor a ledge it
  snaps onto. Two portals touching in a corner each have their window (0.6 off the surface) and rim reach past the
  other's plane; Chrome's 3D sorting splits layers by each other's whole planes, and its software compositor draws
  pieces of the split windows as nothing. A wall portal on the floor beside a floor portal reaches past its plane too,
  but the two don't meet: that draws right (`tools/apart.js` `corner`).
- **The eye out of a ceiling portal.** The eye is `EYE` (50) above the body's centre, so out of a ceiling portal it
  would be up to 50 above the ceiling, behind that portal: its window then got a perspective of a few px, drawn right
  under the eye (the "stretch"). The eye stays `EYEC` (4) below the ceiling (camera and aim ray), and a portal's
  window, rim and fill are hidden while the eye is well behind its plane (`--ebh`: 0.5 behind; by
  `visibility: hidden`). Not earlier, and not `display: none`: walking into a portal the eye gets within 0.6 for a
  frame or two before the teleport (the window vanished: a flash), and coming back from `display: none` restarts the
  opening animations.
- **No portal seen from behind.** Out of a wall portal the eye arrives up to `PNEAR` behind the other one and walks
  out. Between 0.5 behind its plane (`--ebh`) and its window's plane (0.6 in front) the window was drawn and its back
  faced the eye from about a unit away, at the clamped 1 px perspective: a frame or two of a hugely magnified wall, the
  "big flash", in about one transit in seven (when a frame landed in that 1.1). The portal's parts are
  `backface-visibility: hidden` (`ui.css` `.pt>*`): the compositor drops them per frame once the eye is behind them.
- **The eye just out of a portal** (`EYEB`, `EYEP`, gen.py's `.cam`). The crossing maps an eye up to `PNEAR` in front of
  A's plane to up to `PNEAR` behind B's, so for the pass that crosses the camera stood outside the room, behind the
  surface it came out of. Looking straight out of a wall that shows nothing, but wherever the view grazes that surface
  part of the screen looked past it: out of a floor portal looking level (the lower half under the floor), out of a
  wall after a floor portal (looking along it), out of a wall at an angle (a band at the screen's edge). There it saw
  black, or the backs of faces (culled from behind, so the faces behind them): walls, floors or ceilings "disappearing
  for a split second" after a crossing, for a frame, longer on a slow machine (walks straight from wall to wall never
  show it). So while the eye is within `EYEB` (3) behind a portal's plane and
  over its hole (the ellipse's box, 10 wider), it's drawn `EYEP` (1.6) in front of the surface: past the window's plane
  (0.6) by its perspective's floor (1), as the eye always is going in (`PNEAR`). That's a step forward of at most 4.6
  for a pass, then it walks on; the engine's eye (the aim ray, the crossing) is unchanged, and `EYEC` is the same guard
  for a ceiling. smoke's `exit` drops the player through two floor portals and checks the drawn eye per frame and a
  pose 2 under B. Walking costs the same (1.02×, interleaved, unleased). Tools: `experiments/flicker.js` (crossings
  screencast, `flicker.py` flags frames unlike their neighbours), `experiments/pose.js` (one camera pose held still by
  an `!important` rule on `.cam`'s inputs: the crossing frame, which a screencast usually skips). Ruled out on the way
  (`experiments/tilemem.js`, Chrome's tile manager traced through crossings, `GPU=1`): out of tile memory (512 MB,
  the page uses 30–60 MB at 2×; a 64 MB budget does drop parts of faces at a crossing, drawn as nothing) and frames
  drawn before their tiles were rastered (none near a crossing).
- **Teleport (LP, a level after the last one).** At LF, `tpA{i}` is 1 for a body whose final centre is within `PNEAR`
  (2.5) in front of A's plane or `PDEEP` behind it, moving into it, inside A's ellipse, both placed (held or not). Crossing
  that early keeps the eye (level with the centre in a wall portal) off the plane: closer than the window's 0.6 off the
  wall it saw the bare wall, closer than 1.6 the window's perspective was clamped (1 px) and drew distorted, the flash
  going through, in about one transit in four (the flash on the way out of the other portal: above). A body comes out up to `PNEAR` behind the other portal, moving out, so
  the direction test keeps it from crossing back. On LP, blocks gated on it redeclare the
  body's writeback: with `(a, b, c)` its coordinates in A's frame, position `cB − a·tB + b·bB − c·nB`, velocity and
  spin by the same map, orientation `q_B · (0,0,1,0) · conj(q_A) · q` (the map is a rotation: 180° about b, between the
  two frames). Same for B to A. A portal shot wakes every body (`NSC = 0`), so what rests where a portal opens falls in.
  Any body but the player crosses later, once its centre is `PHYST` (4) behind the plane (it needs no eye kept off the
  window), and comes out `PHYST` in front of the other portal: one resting half through doesn't hop between the two on
  a hair's motion.
- **Gravity through a portal.** The part of a body through portal P is in the other room, where gravity pulls along
  that room's down: carried back through P it is `M⁻¹·down` (`mgA`, `mgB`: the map's inverse, a rotation). A body (not
  the player) whose centre is inside P's ellipse, a fraction `f` of its extent along P's normal through (`pfA{i}`,
  from the centre's depth), gets `(1 − f)` of this room's gravity and `f` of that one, added to its velocity at LF; while
  it straddles, the velocity along the normal is damped (`PDAMP`, 3/s, most at `f` = 0.5). Out of a wall portal the
  part through pulls sideways; between two floor portals it pulls up, so a box dropped into one bobs through both and
  comes to rest half in each, then sleeps (with full gravity to the plane each crossing cost it 5 units of height, and it
  ended hopping between the portals every few frames, never sleeping). (A box resting at the plane stores a
  velocity of −g·h: the step's prediction adds full gravity, the correction at LF takes the part through back out.)
  The player too (flag `pgf0`, L0), by its centre, though it crosses when its eye does, EYE above: into a floor portal
  its centre is 50 through by then. With this room's gravity all the way there, it came out of the other floor portal
  50 above it at the speed it had 50 below this one: 2·EYE of height for nothing every pass, and between two floor
  portals it rose until it hit the ceiling. Its fraction runs down to `PDEEP` (the crossing's band),
  it gets only the change along P's normal (out of a floor portal into a wall one the other room's down lies along the
  hole: the player sank sideways and stalled short of the crossing), and the damping only where gravity along the
  normal reverses (two portals facing up), so a walk through a pair of wall portals, or a floor and a wall one, keeps
  its speed. Through two portals facing up the player now crosses only with the speed for 50 more units against the
  reversed gravity (≥ 400 units/s at the plane: walking in, ~265, doesn't), and it settles half in
  each like a box (`tools/bob.js out/cascade.html 0 0 0`; from 200 up, `200 0 0`: each pass peaks lower).
- **The rim.** The surface around a portal's hole is solid, and so is the hole's edge. While a body's centre is inside a portal's ellipse
  (where the surface's plane lets go: the hole) and within its radius + 8 of the plane (`rmf{i}`, L0), one more contact
  group, `R` (rigid3d's `M.CUSTOM`: a group that is no plane, its contacts given per body), with contacts solved as
  one patch: the box's corners outside the ellipse that crossed the plane by a little (6, plus 1.5 steps of the speed
  along the normal; deeper ones came through the hole), pushed back to the centre's side, as a soft patch; on a
  platform's top, only corners over the platform. And the rim point nearest the centre (the ellipse scaled radially)
  and the one opposite it, each tested against the box (inside it: pushed out through the nearest face) or the sphere.
  A box dropped off-centre lands on the rim, tips about it and falls in turning; one thrown at a wall portal's edge
  bonks and spins; a box longer than the hole lies across it. Separate groups pushing the same way from the same state
  each push the whole way (the plane batch sums a body's groups): one rim point under a box lying across the hole
  rocked it, H and R as two groups bounced it, and the rim where a wall portal meets the floor, with the floor, made a
  box hop and never sleep. So: one group, both rim points, and the rim gives way by how much its normal agrees with a
  room plane the body touches. A wall portal's bottom touches the floor, where the ellipse narrows to a point: a box
  sliding along the floor into it met the arc and stopped (smoke's `throw` does that), while the player walks in
  there; within `RIMF` (24) of the floor a wall portal's rim gives way. Not the player: it fits through (its centre
  within ±34 of the middle), and the rim would trip it. `tools/bob.js` drops and throws bodies at portals and logs them.
- **The camera through a portal (Portal's reorientation).** The player crosses when its *eye* does (`eA{t,b,n}`, the
  eye EYE above the centre plus the offset below), not its centre: into a floor portal the centre is then 50 through,
  into a ceiling one 50 short; wall portals, level with the centre, are unchanged. The camera then goes on exactly as
  the window showed it: its axes (the rows of the view rotation `Rz(RL) Rx(PT) Ry(yt)`: right, down, back with y down)
  map by the portal's rotation like a velocity; the new pitch is the forward's, the yaw its heading (where the forward
  is vertical, the heading of the camera's up: a 1e-4 blend), the roll (`RL`, `rotateZ` outermost on `.look`) the angle
  from the upright camera's up to the mapped up about the forward. The eye keeps its place too: `O = M·O + EYE·(y − M·y)`
  (`OX`–`OZ`, added to the eye in the camera, the aim ray and the crossing test). Then the roll, the pitch past
  `PMIN`/`PMAX` and the offset ease back by `exp(−t / REORIENT)` (0.09 s, per physics step; 0.18 while both passes of a frame did it, the same speed; below a threshold they snap
  to rest): the look direction stays while the view rolls upright, as in Portal (Christian Le's LAMP portals: the roll
  "gradually moved back toward zero after teleportation"; Froyok's UE4 portals carry the full rotation and leave the
  re-orienting open). The aim ray and the windows' corner casts unroll the screen point first, the held body's
  screen position is rolled. `tools/turn.js` (floor, wall, ceil) screencasts a crossing and prints the biggest change
  between two frames: none above walking's (~10) at the crossing. Walking costs the same
  (0.98×, 16 interleaved rounds, unleased). Getting close to a floor portal before crossing, the window's K steps up
  and a frame can show its tiles still blurred.
- **The tractor through a portal.** A held body uses the portals like any body (holes and teleports). `GT` keeps the portal it is seen through
  (0 none, 1 A, 2 B): the held body teleporting through P sets it to P, or back to 0 if it was seen through the other;
  the player teleporting through P sets a body seen through P back to 0 and one on this side to the other portal. While
  `GT` is P the spring's target, the aim point, is carried through P (`pmap`, the teleport's map), so pushing the aim
  into a portal sends the body through and pulling it back out brings the body back through the other; the launch
  direction is carried the same way, and the beam points where the body shows through P. The pick reaches through a
  portal: if the aim ray meets a portal's ellipse from its front before any body, a second ray cast (rigid3d's
  `ray_cast` with its own prop names, `pre='hq'`, the boxes' axes reused) goes on from the hit carried to the other
  portal, in the carried direction (the same length, so the range adds up); a body hit there is held with `GT` = that
  portal and comes back through it. The second ray starts at the eye carried through the portal, and the nearer hit of
  the two rays wins: a body halfway through is seen in four parts, each on one ray (in front of P and behind it, seen
  as its ghost in P's window, on the first; behind Q, its ghost sticking out of P, and in front of Q on the second),
  and a hit behind either plane counts only for a body near that portal (anything else there is under a platform).
  `tools/carry.js`: carry through, reach through, back off, launch through. Cost:
  none measurable (walking, nine bodies moving, holding: within the noise of an A-vs-A copy).
- **Globals** `GI GT WP YP PA* PB*` are registers written from LF (`NGI`, …); the clock, the inputs seen (`QS`), the latches, `AP` and `YT` from `#LT`. `--rst` resets them to `#INI`'s start state. Gravity is fixed; css-physics's shake, gravity switch, touch input and Firefox/WebKit fallbacks are gone.

- **What each pass computes** (2026-12-23). A frame has two style passes: the first steps the physics and writes the
  registers, the second reads them back (Chrome reruns style when the view timelines moved) and moves the view. Whatever
  the second needn't touch is locked or on an element that doesn't change:
  - **The levels and the register cells are locked on a pass that writes nothing** (`#LM`, `#L1`: `content-visibility:
    hidden` unless `--go`, a flag of `#LT`: it steps, or reset or a gun's tile is pressed). Their style isn't recalculated and
    they aren't laid out, and the view timelines go on reading the cells' boxes (Blink keeps a timeline whose subject is
    locked active). It also ends a creep: on the second pass each cell was written again from the read-back's 6 digits, a hair off, so a
    cell or two moved and the readers restyled in the next frame. While a body is held `#LM` stays open (the beam is painted from
    `#L0`) and the lock is `#L1`'s. `#LT`'s own registers (`.regs.rt`) are outside, locked by `--wt`: they start the clock on
    a load, and a cell never laid out has no box to read (a page locked from the start never steps).
    With everything asleep, the player too, and the view still, both stay open: there is next to nothing to skip then (3
    elements of 21), and whenever a lock comes or goes Blink rebuilds the compositor's layer list
    (`PaintArtifactCompositor::Update`), though nothing is painted: standing still cost 1.15 of the page without locks, and 1.03
    with them open (`stepab.js idle`). While the view turns (the cursor in a zone, the look stick pushed) they work as ever: 56
    elements a frame, not 91, and 0.74 ± 0.04 of the style time (`stepab.js look`).
  - **The cells are in groups** (`.cel0`…, `.celp`), each open only while its body is simulated, or on a shot (the portals').
    Each has a scroller of its own, inside the lock. With one for all, a page zoomed (or a window moved to a screen of another
    density) laid the scroller out again and not the locked cells: 75 of the 136 registers read something else, and bodies and
    portals were somewhere else at once (smoke's `zoom`).
    So a register nobody writes needn't be declared either: the portals' next values are, on a shot or reset alone.
  - **`#LT` is a layout root** (`contain: layout size`): a lock that comes or goes is a layout from there (16 boxes) and not
    from the page's (28, and the root scroller's own work).
  - **Read-back readers** (`#LR1`…, `cssgraph.readback`), by what moves together: the portals with their frames (`--At*`…:
    ~50 `if()`s, worked out on a shot), the bodies but the player, the player and the view. An element restyles when one of its registers moves
    and then works out all its read-backs.
  - **No heavy declarations on an animated element.** Where an animation sets a custom property, Blink runs the element's
    cascade twice, every declaration in it. So the read-backs' elements have nothing else: the clock, the input and `#LT`'s
    registers are animated on `#LC`, `#LT` inside takes them with an explicit `inherit`; the readers' flags are on `#LS`;
    the portals and the weapon are animated on `.prt`, around `.view`, which has the eye alone.
  Firefox has none of the locks (`@supports (scroll-initial-target: nearest)`): there every pass computes everything,
  as in WebKit, which also needs a copy of whatever an element takes with an explicit `inherit` (§7, gen.py `take`).
  What this is worth: §5 "Where a walking pass goes".

## 4. Rendering

- `.prt` animates the portals and the weapon from the registers' timelines, `.view` inside it the eye (`X0 Y0 Z0`) and the yaw (`YT`, `YP`).
  `.cam` is `translateZ(PERSP) rotateX(PITCH) rotateY(yaw) translate3d(−eye)`: the eye sits at the perspective
  distance, and Chrome clips the walls that pass behind it.
- **The static faces are one tile each** (`textures/tiles.js`, `__TILE_<name>__`): the room's floor, ceiling and
  walls and the blocks' faces were stacks of a CC0 texture tinted by a blend mode, with gradient seams and light
  strips. Chrome re-rasters a face whenever its scale on the screen changes, i.e. on every frame of a walk, and such a
  stack is dear to raster: ~2.4 s of raster per second of walking in `levels/rooms.css`, 2 in the lab, ~0 standing
  still (`experiments/rastercost.js`). A face with one image layer (plus the lightmap, which is one image too, and
  inset box-shadows) costs ~10 ms (gradient layers alone, the low preset's, ~12; it's the mix). So `tiles.js` draws
  each stack once, in Chromium, over a common period of its layers, at 2× (crisp up close), and the faces repeat that
  tile; the non-repeating parts are box-shadow bands (a wall's skirting, a side's lip and foot) or baked (a wall's
  shading over its height and the floor's light pool: `bake.py` `STYLE`). Walking throughput (`walkab.js`, distance
  walked in a second): rooms 42 → 52, the lab 96 → 125 (software compositing); rooms on SwiftShader (GPU raster on the
  CPU) 0 → 32: there the re-raster stalled the walk entirely.
- **Off-screen windows aren't styled** (`--wof` on the eye's windows): a window whose box on the screen is empty, or
  whose portal is behind the eye's plane, more than a portal behind the camera or more than its radius outside one
  of the view frustum's side planes (through the eye and two neighbouring corners' rays, `q0`–`q3`, WCM wide) gets
  `content-visibility: hidden`: its copy of the room and the windows within it aren't styled at all (their state is
  kept, so coming into view is one catch-up restyle). The copies had been restyled every frame wherever the portals
  were, over a third of a walking pass (rooms, high: 68 units walked a second against 200 with no windows).
  Walking from the start: the lab 118 → 206 (A is off screen), rooms 45 → 67 (B is). `tools/wincull.js` turns a full
  circle and fails if a window is off while any point of its portal's rim projects onto the screen. (Its helpers
  `--wrx/y/z` must be registered non-inherited: inherited, they restyled the whole copy in a visible window every frame,
  ~400 elements a walking pass instead of ~250.)
- **Faces that can't be seen aren't drawn** (a level with more than 8 blocks; `src/cull.py`, gen.py "Face culling"):
  the floor is cut into 200-unit cells, and each cell's set of block faces that may be seen from it, at any eye height,
  is computed at build (cached in `levels/<name>.cull.txt`, ~30 s for rooms). Seen from above: only the blocks from
  floor to ceiling (walls) hide anything, at every height, so the test is exact in height; a face is seen if a line from
  a point over the cell (grown by 90, a portal's size, so the set serves the windows too) to a point of its footprint
  passes no wall (taken 1.5 thinner each side, so lines grazing a jamb count as open), sampled 16 apart on the cell's
  edge, 32 inside, every 8 on the face. Rooms' 168 faces: 38–105 per cell, median 72. At runtime `.cam` works out the
  eye's cell (`--ecel`, not inherited, handed to `.room` alone) and the cell 20 in front of each portal (`--qcA`,
  `--qcB`, for its windows' copies); a cell's rule on `.room` sets `--cu<face>: 1` for each face it hides, and each face
  hides itself on its own flag (`visibility: if(...)`). The windows' "behind the far portal" faces work the same way
  (`--bh<face>` flags, `display: none`). Cost: ~30% less compositor work per frame (cc's draw: 157 → 99 ms a second
  idle), ~18% fewer restyles per walking pass; walking throughput 37 → 41 (load 10, noisy). `tools/facecull.js` checks
  the page's rules against 3D ray casts from thousands of eye points and portal ellipses (every block an occluder).
  - Rule shape matters: Blink files a rule under its last compound's class or id, and a bare `:is(.a,.b,…)` there is
    filed under every element. A rule per cell on the faces, `.cam>.room>:is(<hidden faces>)`, was tried, lists and
    all, on every element restyled, and walking got ~1.5× dearer; with `.pq:is(…)` it was still
    tried on every face restyled, every pass (92 of 123 ms of selector matching in a second of walking, DevTools'
    selector stats: the trace's `SelectorStats`). Flags on the parent and a one-condition rule per face cost little.
  - Not drawn by Chrome: at some poses in rooms a block face isn't drawn at all (laid out, on screen, plain red, still
    missing), culled or not, and the faces behind it show through. Not reduced to a minimal page yet (alone, or with a
    floor and ceiling, it draws).
- **Portal windows.** A portal is a plane (`matrix3d` of its frame, 0.6 off its surface) with a rim and a window:
  `overflow: hidden`, an ellipse, holding the room again (`.vc`). The window's `perspective` is the eye's distance to
  its plane and its `perspective-origin` the eye's foot point on it, and `.vc` maps the world by the inverse of the
  teleport (B's frame onto (−t, b, −n) of A's). That off-axis projection onto the window's plane is exactly what the
  eye sees through the hole (checked once against a render from the mapped eye: the same pixels).
  In the copy, the wall of the portal it looks out of (it would cover the window) and that portal are hidden, and so
  is the near portal itself while it lies behind the far one's plane (`--pbh` on the copy, `.p<P>>.win>.vc>.p<P>`:
  portals on the two sides of a wall: otherwise it comes out in front of its own window, and its window within, drawn
  whole at K 1, covers the view with a coarse copy, or, on a GPU, a flat fill);
  portals have windows again, level after level (`REC` = 3: two windows within the eye's; a copy's eye is the eye
  mapped through the outer portal, `--vex…`, and its windows are drawn whole at K 1, so only the eye's windows compute
  the corner casts), and at the last level they are flat discs (`.pd`). The copies from the `LOD`-th on (default 2: every
  copy within a copy) are lighter, `.lo`: no body shadows, and the spheres' discs face
  a fixed point `LOD_D` behind the portal the copy looks out of rather than the eye, so they don't restyle while the eye
  moves. Walking with the portals in view, per style pass (16 interleaved rounds, unleased, thread time): three levels
  with the light copies 0.84× three without them, the same as two without (0.85×); the window casts alone 0.97×
  (`REC=1`/`2`, `LOD=99` build the others). Through a portal you see yourself: body 0 draws as a rover in the
  copies and is hidden from its own eye, its ghosts too: in the window copies by `.vc > .bodies > .me > .gg` (ui.css),
  since the player's ghost at Q sits around the eye carried through to Q and would fill P's window. `src/rover.py`: a six-wheeled rover of 38 flat faces (boxes,
  SVG discs and cutouts; treads, eyes, RTG and antenna are painted on, since each face is a layer in every copy it's
  drawn in: docs/PORTAL_COST.md), its turret turned to the view's yaw and its head and gun to the pitch; the chassis eases
  after the player's own turn (`YT`: a 0.45 s transition of its cos and sin, so the wrap never spins it the long way)
  and takes a portal's turn (`YP`) at once; the wheels (mecanum corners, omni middles) spin on the compositor, each
  paused, forwards or reversed by a flag from the velocity in the chassis's frame and the turn it still has to make
  (strafing spins FL and RR against FR and RL, as a mecanum drive does). The rover animates those registers from their
  timelines itself (no inherit chain from `.view`); in the lighter copies only the yaw, wheels still.
- **What restyles per frame.** Everything that follows the eye is a non-inherited property pulled with an explicit
  `inherit` only where used (`.cam`, the windows, the spheres' discs): as inherited properties on `.view` they
  restyled every element of the three copies every pass. The spheres' discs, which turn to the eye, have their own
  wrappers (`.discs > .dw`), so a box's wrapper and faces never restyle when only the eye moved. (The wrapper passes
  the eye on with an explicit `inherit`, so it restyles with its disc; folding the two into one element measured no
  faster, and the wrapper now holds the disc's ghosts.) An element whose own values change has *all* its children restyled if
  one takes a value with an explicit `inherit`: so a portal is two `.pt`s in one place, the window's (`.win` takes the eye) and
  the one with the lid, the rim and the ripple, which were restyled with the window every frame, finished animations and all.
  The same holds for the engine: nothing that changes every frame may be inherited into it. The clock, once read back on
  `#LS` as an inherited property (`--TPl`), restyled every level with everything asleep, all 90 register cells and the
  view on every frame (idle 5 ms per pass instead of 2.5). What only a touch screen uses is computed only there, in
  `@media (pointer: coarse)` blocks: `#LT`'s touch registers and declarations and the player's reader's read-back of the touch wake.
  The sticks' and presses' readings (`--kxpA`… `--thP`) are animated on `#LC`, taken by `#LT` and not inherited, and the wake is
  worked out there and passed up in a register (`TH`). The sticks restyle only when a finger moves, lands or lifts (they
  sit outside `.tpz`, whose clock is inherited; `experiments/touchidle.js`: idle style per frame 0.6× of the pads
  before, which swung every frame). A register that isn't registered is inherited too, its value the substituted text:
  register every register. `IDLE=1 RAW=1 tools/restyled.js` (`TOUCH=1`) lists the register cells that restyle and
  `experiments/ltwake.js` the properties of `#LS`…`#LW` that change from frame to frame (sampled once a frame: it misses
  a value that flips between a frame's two passes).
- **Sharp windows up close.** A window is a render surface (`overflow: hidden` around 3D content), and Chrome rasters a
  surface whose path to the screen has perspective at the device scale, whatever its size on the screen
  (`cc::EffectTree::UpdateSurfaceContentsScale`: `ComputeTransform2dScaleComponents` falls back under perspective).
  The window's texture was its 100×160 layout size, magnified ~14× at 40 units. So the window is laid out `K` times
  its size and scaled back (`scale(1/K)`; perspective, perspective-origin and `.vc`'s map times `K`: `scale3d(K, K, K)`, since the perspective
  distance scales too, a `scale(K)` left depth unscaled and moved the view at every step of `K`): `K` = `WSS` ×
  PERSP × the view's scale on the page / the eye's distance to the portal's rectangle, rounded, 1…`WMAX` (`gen.py`:
  0.6 and 4). A higher cap was sharper but, in software compositing, a screen-sized surface per frame near a portal
  stalled the player at a floor portal. Up close that cap left the last moments before going through badly magnified, so the pixel
  budget counts only the part of the portal's plane on the screen: each corner of the view (15% larger, for the look's
  easing; the pointer's part of the look reaches the windows as `--lkx`/`--lky`, explicitly inherited) is cast onto the
  plane, and the part is the box around the four hits inside the ellipse's box, in whole units (`--wx0`…). Where a
  corner's ray misses the plane (a portal at a slant) the box is the hits plus the two lines along which the view's
  split sides meet the plane, run out to the portal's edge (gen.py has the geometry): ~45 values per window per frame,
  so declared only while the portal is near enough for a `K` above 1 (`--wnr` on the portal, a container query: walking
  1.03×, into a near portal at a slant 1.02×, interleaved, unleased). Further off a missed corner makes it the whole
  window, and no hit at all culls it (`--wof`). `K` is the
  eye's need within a pixel budget for the box (`WAREA`: the whole window still gets at most `WMAX` at a 1280 px page),
  up to `KMAX` (256); up close the box is small, so `K` reaches tens. `K` is a power of 2 (the nearest, in log
  space): each step re-rasters everything in the window, and whole steps of a `K` ∝ 1/distance came every frame or two
  up close, so the copy's walls never finished rastering on a GPU (missing tiles show the window's background, now
  wall grey, not black: walls "going black for a second"). Walking into a portal `K` now steps 1, 2, 4, 8. `experiments/kjump.js`
  shows the steps of `K`. The spheres' discs are laid out `DSS` (3) times their size for the same reason
  (a layer under perspective is rastered from the scale at its corner, rounded): `build.py`.
- **The window's cut.** The window is laid out as a circle (`border-radius: 50%` on a square 2 `PH` `K` wide) that its
  transform squashes into the ellipse; `.vc` in it is stretched back by `PH / PW`. Chrome cuts a rounded clip in the
  shader only if its four corners are equal and circular and nothing but a 2D translation lies between
  (`PropertyTreeManager::ShaderBasedRRect`). An ellipse, or a `clip-path`, gets a synthesized mask layer: a texture of
  its own that multiplies (`kDstIn`) what's drawn behind it. Blink pads that layer by "about 2 screen pixels" a side,
  measured by projecting the page's top left pixel onto the window's plane (`AdjustMaskLayerGeometry`), at most 1000.
  Beside a corner that pixel looks almost along the portal's wall, so the padding reaches hundreds of pixels and changes
  on every frame the view moves: the whole mask is rasterized again each frame, and where a tile isn't ready it counts
  as transparent and erases the window, with straight edges at the mask's tiles (the glitch of two portals side by side
  in a corner on a Retina Mac). With the circle no mask exists: `tools/winmask.js`; nor while it opens (below). The MRE: `../bugs/chrome-perspective-clip-mask-size.html`.
- **The flash (open, 2026-12-23).** On the user's Mac a wall, a part of one or the ceiling is flat white, grey or black for
  a moment while walking through a portal. It has never shown here, so it isn't fixed. What it isn't, each with its check:
  - *The page's geometry or state.* `experiments/step60.js` draws every frame of a crossing at exact times. 58 crossings
    looked at frame by frame (every kind of exit, angles, corners, while turning, 60 and 120 Hz, frames of 8 to 67 ms): each
    frame right. (The same claim of 2026-12-22 rested on a harness whose page ran in real time, 17 to 83 ms a frame.) At a
    Mac's 2x, 8 crossings of the telltale page (below), 379 frames: none of its colours in any. With a Mac's Skia Graphite and
    its reuse of undamaged render passes (`MAC=1`): the same pictures, 0.05% of the pixels apart at most, on edges.
  - *A tile that comes late.* `tools/blank.js` slows the raster until a sixth to nearly all of the frames are drawn while
    newer tiles are awaited, at 1x and at a Mac's 2x: none was drawn without a tile. Chrome shows a new state only once
    its visible tiles are there, also under a trackpad's scroll, and gives a draw up when a layer the compositor moves by
    itself (a rim's spin) lacks one. The same with the layer tree in the GPU process (`TreesInViz`: over 600 frames). Nor
    is it memory: a MacBook's window (1512x860 at 2x) held 99 to 294 MB of tiles, of a budget of 512, and a Mac's is no
    smaller.
  - *A window's surface cut off*: cc silently cuts a render surface at the GPU's largest texture (16384 px on Metal, 8192
    here). In that same window none had a side longer than 2660 px.
  - *A picture decoded late* (cc's checker imaging). Chrome defers only `<img decoding=async>`; a CSS background is decoded
    before its tile is rastered. No deferred decode in any trace of the game; one in the check's control.

  The colours are a clue. Where a tile or a face is missing, what's behind it shows: near-black in the room (`.view`'s #1a1e25
  to #07080a), wall grey in a window (`.win`'s #4a4d52). A face painted before its picture is there is light grey (its
  background colour, #707883 to #c2c8cf; with the picture there Chrome doesn't paint that colour, nor draws a late tile in it).
  Pure white is the display compositor's answer to a texture it can't read (`Viz.CreateFallbackImageResult` in
  chrome://histograms). And the rover, you, is white, grey and black, large and flat where a portal shows it close by: 8
  to 12% of the picture around a crossing in a corner, gone within 10 frames of it.
  What's left untested is a Mac's GPU process: its field trials (M162's `fieldtrial_testing_config.json`) include what Linux
  can't run, the display on a GPU thread of its own (`EnableDrDc`), on Graphite and Metal.

  **On the Mac**, in this order (`python3 experiments/telltale.py` writes the two pages):
  1. `chrome://version/?show-variations-cmd`: keep the page's text, the exact set of trials, to run here.
  2. `out/telltale.html`: walk through portals until it flashes, and note the colour. Red: a tile or a face of the room was
     missing. Green: the same in a window. Magenta: a face without its picture. White: a texture the display couldn't read.
     Cyan: the rover. (Hairlines of red or green where faces meet are normal.) A screen recording (Cmd-Shift-5) keeps what the
     display showed; the frame recorder reads the tab, and may not see a fault later on.
  3. `out/quiet.html`: the same places in the lit walls' colours. If it was red, green or magenta, the flash should be hard to
     see here, and these colours can go into `ui.css`: they cost nothing, and at rest only hairlines differ.
  4. `out/telltale.html` without the trials. Quit Chrome first (Cmd-Q) and use the same profile (a new one has other trials, or
     none yet): `open -a "Google Chrome" --args --disable-features=TreesInViz,EnableDrDc,SkiaGraphite`. If it never flashes
     there, leave out one name at a time.
  5. A trace. Quit Chrome again, then `open -a "Google Chrome" --args --trace-startup=cc,viz --trace-startup-format=json
     --trace-startup-duration=20 --trace-startup-file=/tmp/flash.json http://localhost:8765/…/telltale.html`, and walk through
     portals at once: it records its first 20 s and writes the file by itself. If it flashed, `node tools/blank.js
     /tmp/flash.json` says whether Chrome drew without a tile or a picture (150 KB a frame; no quads in it, so cc's count only).
- **Textures** (CC0, `../css-physics/textures/SOURCES.md`; the files are its `derived/`, inlined by `build.py` as
  `__TEX_<name>__`; in the deployed game and playtest pages files beside the page, `../deploy/split-images.py`, so that the first frame
  doesn't wait for them): tread plate floor (luminosity-blended, so the floor keeps its hue), concrete walls and ceiling
  (multiply), and one material per box overlaid on its lit colour (`ui.css` "each box a material"). Plain CSS
  backgrounds, no SVG filters: in software compositing they cost nothing measurable; on SwiftShader the wall textures
  are expensive (§5).
- **The rim** is one layer per portal: an SVG (per colour, `build.py`) of a glow, arcs, sparks and the crisp edge drawn
  on a circle, turned and squashed into the ellipse by `scaleY` after the turn, flickering: compositor animations of
  `transform` (the same function list at both ends, only the angle differing, so it interpolates function by function)
  and `opacity`. As custom properties animated on the main thread, the eye's two rims restyling every frame cost a
  fifth of a walking style pass, and the turn stuttered at the engine's frame rate. (Their flicker's `--fo` once
  shared its name with a touch reading, whose registration won: a still rim drew at opacity 0. Page and
  engine names must not clash.) What made it cheap enough to draw (each step measured): `will-change: transform` (otherwise the turning
  layer is re-rastered every frame: its raster scale under perspective changes as it turns); the image in a rule
  without `var()` (through a `var()` every restyle parses the `url()` again and repaints); one layer, glow included
  (each 3D layer is drawn per pixel in software compositing, transparent parts too); no mask or blend mode (render
  surfaces redrawn per frame).
- **The lid** (`.fill`). A portal without a partner is a shut lid; one with a partner has it over its window while the
  pair opens. In the eye's view it is a whirlpool: two sets of spiral arms on a dark disc, turning at 7 s and 2.9 s a
  round, and a pulsing eye; in the windows' copies, a still disc. Three layers, compositor animations of `transform`
  only. All bitmaps `build.py` computes (256 px index images, a palette per portal colour: `lidmap` the arms, ~20 KB each,
  `liddisc` the disc under them), for their tiles are made again each time the lid shows: as blurred SVG paths, as the
  rim is, the arms took ~0.5 s of raster work on every shot, and the disc as a gradient in oklab was most of the rest. Laid out as a circle and squashed, as the window is, so its clip needs
  no mask.
- **A portal's birth.** `PAn`/`PBn` flip on each shot of that portal (LF, gated on `psa`/`psb`, one live pass); `.pA`/
  `.pB` get `--np` and their parts pick one of two identical animation names with `if(style(--np: 1): …1; else: …0)`, so
  every shot restarts them. `--nq`, the parity of both, does the same for what both portals play on a shot of either:
  1. 0 s: the new portal is a dark disc at once (`.bk`, until 0.14 s) and its rim and whirlpool burst out from a point
     over it (past their size by 0.14 s, then back); its partner shuts and does the
     same, its rim standing.
  2. 0.13 to 0.63 s: both open from the middle, on the same timing. The lid's image (`.ir`) has a hole, `LHOLE` (7%) of
     its radius, that the eye plugs; the eye bursts and `.ir` is scaled up 15 times, until the hole is past the edge.
  3. 0.64 s: the lids are gone (`display: none`; with `visibility: hidden` alone Chrome took their endless turning off
     the compositor and restyled six elements every frame from then on). In the copies the lids fade instead (0.4 to
     0.65 s).

  All of it on the compositor, so it goes on through a long main-thread frame, and nothing on a window itself: an
  `opacity` step there (to hide the new one's until its lid was up) made Chrome redo all that's in it, 2x the main
  thread's work of the whole opening. Until 2026-12-22 the window grew as a
  `clip-path` ellipse, a mask layer on every window, the copies' too. (Tried: `content-visibility: hidden` for the first
  0.03 to 0.25 s, to spread the styling of a pair's first copies of the room over several frames: more work in all, 1.2x
  main's time to load rooms with a pair and get a box through it, on a 4x slowed page.) A one-off step like that (`visibility`, `display`) is an animation of its own, 1 ms long
  after a delay: in the same keyframes as a `transform` it would put the whole animation on the main thread.
  **A shot's raster** (`RasterTask` thread time per opening, software, 640 px wide): ~200 ms until 2026-12-22, ~40 since.
  Little of it was the opening's: every wall in every copy of the room was painted again on each shot (the portal light
  below), and the moved portal's rims in the copies, scaled up from 0, were rasterized again with their blurs (they
  stand still now).
  `tools/lid.js` checks the behaviour, `tools/opencost.js` measures the cost and saves the opening's frames,
  `experiments/openab.js` compares it with another commit's, `experiments/shotframe.js` the frame the shot lands on.
  Against main before it (3691f99; cloud VM, software): moving a portal 0.90x in all (main against itself 0.98x), raster
  0.33x, draw 0.81x, the main thread ~1.05x; placing the second portal of a pair 0.99x. The shot's frame: no difference
  beyond the noise (0.96x, main against itself 0.86x).

  The ripple, `.rip` (eye's view only), is a backdrop filter: `backdrop-filter: url(#warp)`, an `feDisplacementMap`
  (scale 170) of a radial wave packet (`build.py` draws the map as a PNG), on an element 3.8× the portal in its plane that
  grows from 0.3 to 1 over 0.24 s and snaps back to 0.22 in 0.12 s; it bends the wall, floor edge and skirting close
  around the portal. It lies under the portals (0.3 off the wall, they're 0.6): over them it smeared the lids and the
  windows. It is the opening's dearest part, by its area and
  time (5× for 0.45 s until 2026-12-22: every draw cost twice what it does without it, software compositing). Chrome applies the displacement over the element's box on the screen, not exactly its ellipse, which a short
  wave hides.
- **A body partway through a portal** (ghosts). The part behind P's plane is hidden behind P's window, so the part that
  comes out of Q is drawn by a ghost: each body's wrapper (and a sphere's disc wrapper) holds `.gg > .gh.gP > .gm >`
  the body's faces again, `.gm` mapping it by the teleport map P → Q relative to the wrapper (`matrix3d`: the map's
  linear part, and the shift that takes the body's centre to its image). The ghost's part that maps behind Q's wall is
  hidden by the wall and Q's window (which shows it from the other side); what sticks out of Q is the part behind P.
  The eye's view has both ghosts per body, the copy in P's window (the view out of Q) P's, so looking into P the body
  goes on through it. A ghost shows while the wrapper's flag `--gsP` is on: the body straddles P (its centre inside P's
  ellipse, within its bounding radius of P's plane). A looser test (the centre near P's centre) drew a third copy sunk
  in bare floor beside Q when the portals were side by side; the exact test costs nothing measurable walking. A
  sphere's
  disc, set 0.7 r towards the eye so that no plane cuts it, goes through the centre while the flag is on (`--dz` 0), so
  the portal's plane cuts it in the 3D sort: half a disc each side for a sphere half through; the ghost's disc faces the
  eye carried back through Q (`--gex`). Cost (`experiments/shadecost.js` through `ab.js`, interleaved, unleased):
  walking 1.03× (an A-vs-A copy 1.03), nine bodies moving 1.08× (one more restyle, `.gg`, and the flags per moving
  wrapper in each scene copy). What it took to get there: a straddle test per ghost (ellipse and plane) cost 1.21×
  walking and 1.17× moving, because a sphere's disc wrapper restyles every frame the eye moves and its ghosts inherited
  the eye; the flags moved to the wrapper and the mapped eye into `.gm` (styled only while shown): 1.13×; the distance
  test: 1.06×; `.gg`, which passes the pose and eye on only while a flag is on (otherwise its values never change, so
  Blink leaves the ghosts below it alone; a wrapper recalculates all its children whenever its own values change, since
  `.bd` or the disc inherits explicitly): 1.03×. Cutting the discs with `clip-path` (a half-plane as a large quad)
  instead of the 3D sort put the clipped disc behind the wall in the sort: a large clip quad reaches through the wall.
  A sphere's ghost is only its disc's: the rings' planes split the far portal's rim in the 3D sort, and pieces of the
  rim then sorted behind the wall (a block of wall where the glow should be); the ghost disc still leaves a faint gap
  in the rim at times. With the portal recursion (REC), each eye's portal's copy has its ghost; the lighter copies
  (.lo) have none and compute no flags. `tools/ghost.js` checks it. A ghost's faces are lit by their mapped normals:
  each face's term takes the light carried back through the portal, `Lᵀ·light` (`--lgx`… on `.gm`). Lit as the body
  itself, a ghost between two floor portals (where L turns it upside down) showed its top faces dark beside the
  window's view of the body's other half, lit right: a box resting half through read as two boxes.
- **Platforms** are static faces in `.room` (so in all three scene copies), each placed once by its own rule
  (`.pq<k><face>`): a top with a lit edge, the sides, and a bottom for the two off the floor.
- **Baked lighting** (`src/bake.py`): the platforms' shadows and ambient occlusion on the static faces (the floor,
  the walls, every platform face), so a platform off the floor shows where it is: its shadow lies straight below it,
  sharp near it and softer the higher it floats, and a face meeting another darkens along the seam. Per texel (8 units
  on the room, 5 on the platforms) it ray-traces the platforms' boxes: the direct light is the ceiling's, in a lobe
  around straight down (cos^40, cut at 35°), the share of it weighted by the face's normal that gets past the boxes;
  the ambient occlusion is cosine-weighted rays occluded by a box or a room surface within 90 units. The result is
  relative to the face's own look (L = (0.18 + 0.82 S)(1 − 0.75 O)): the faces keep their colours and only gain
  shadows. Each lightmap is a PNG of one dark blue whose alpha is 1 − L, drawn as the face's `border-image` with
  `fill` and no slices (the whole box): painting dark at alpha 1 − L is multiplying by L, without a blend mode and
  without touching the faces' background layers. 24 maps, 33 KB. The bake is pure Python over 16 processes (~2 s)
  and cached per level in `levels/<name>.baked.css` (committed; rooms takes ~20 s), keyed by the room, the platforms, the parameters and bake.py's
  source, so a build bakes only after one of those changed. `BAKE=0` builds without it. Static layers raster
  once: walking costs the same (`experiments/profile.js`: draw and style within the noise). The bodies move, so
  they get no baked shadow.
- **Balls with materials** (`gen.py` `BALLMAT`, `BALL_MATERIALS`; ui.css `.mt<k>`; `BALLMAT=0` builds the plain
  discs): each ball (not the player) has one of four textures (leather, felt, marble,
  oak, tinted by its colour; a level's `--material`, else in turn: the lab's are marble and oak), and the texture
  rolls with it. Its disc clips the ball's cube, drawn as the cube's three faces towards the eye, each a 2D `matrix()`
  on the disc: the cube projected orthographically along the line to the eye, M = G R (G the world in the disc's
  frame, from the unit vector to the eye; R from the orientation's 3 values, which the disc wrapper now animates too). Of each
  axis's two faces at most one faces the eye, so one element per axis takes the side towards it (it swaps edge-on,
  where it has no area), and faces towards the eye never overlap: no sorting. Each face is a layer (`will-change:
  transform`), rastered once; the compositor moves it. Over them `::after` draws the shading, the platforms' shade
  (`--ls`) and the held tint (no rings, held or not). The light copies (`.lo`) and the low and min presets
  draw the plain disc, and low and min compute none of the cube (gen.py "Quality low and min: plain balls"): the disc's
  matrix is `initial` there (its declarations lose the cascade, so they're never evaluated) and the wrapper reads no
  orientation (4 read-backs instead of 8 under min); `tools/quality.js` checks it. Under min, walking, the discs went
  from 1.25 to 1.05 ms of a ~14 ms pass (`experiments/elemcost.js`, load ~13; ~2%). What didn't work: css-physics's own way (a 3D cube in a masked sprite,
  `fx3d.sphere_facets_css`) under any clip on the disc (overflow, mask, clip-path) lost a piece of the top face with
  software compositing (`bugs/chrome-software-3d-split-under-clip.html`); the faces painted into the disc (no
  `will-change`) re-rastered it every frame the eye or the ball moved (5-20x the plain discs' raster time); six face
  elements and a wrapper restyled ~0.45 ms more per walking pass than the plain discs (three on the disc: ~0.3).
  Cost against main (interleaved, unleased, load 5-6; A-vs-A in brackets): walking in the lab, style per pass 1.08x
  (IQR 1.01-1.15; 0.99); every body moving (`tools/movecost.js`) 1.035x (1.00-1.10); both balls close up
  (`experiments/ballcost.js`, 9 rounds): strafing 1.09x per pass (1.02), rolling 1.12x (1.03) with the frame rate
  0.98x (0.95), raster and draw no higher (the hidden rings draw nothing). The page is 44 KB bigger (28 KB gzipped):
  build.py inlines only the materials a level uses.
- **Bodies in the platforms' shade** (`gen.py` `BAMB`, `shade_expr`; `BODYSHADE=0` builds without it): `--ls`, the
  light at a body's centre, from its position under each platform off the floor (coverage per axis ramping over a
  penumbra that widens with the depth below, the bake's lobe; the product over platforms; 0.45 in full shade),
  rounded to 1/16 so its faces restyle only when it crosses a step. The engine computes it once per awake body and
  pass (`NSH<i>` on `#L0`) into a register, `SH<i>`, which the body's wrappers animate `--ls` from (the scene's start
  values, `--iSH<i>`, are computed by the build; computed per wrapper, in every scene copy, it cost ~0.14 ms per
  floating platform per walking pass). `.bx` mixes it into each face's colour; a sphere's
  disc takes `--cl`, its colour shaded on the wrapper (a registered colour), because the disc restyles every frame the
  eye moves and its background should stay as short as before. The player's own wrappers skip it (walking adds no
  work). Cost (`experiments/shadecost.js` through `ab.js`, interleaved, unleased, load 10-15): walking 1.05× style per
  pass (IQR 0.98-1.08; an A-vs-A copy 0.95: noise), and the same elements restyle; the worst case, nine bodies
  tumbling through the island's penumbra, 1.14× (IQR 1.10-1.24; A-vs-A 1.04): ~12 more face restyles per pass (the
  light changes a step nearly every pass there) and the calc on every moving wrapper in all three scene copies.
  A body falling in the open or resting in full shade restyles nothing more.
- **Quality presets** (min, low, med, high; the picker at the top right). Hidden radios before `#app` (high checked);
  their labels sit in a zero-height sticky strip at the top of the gun wheel's scroller (`.qset` in `.gw`), so a click
  keeps the focus on `#app` (a hidden control is never focused), the wheel over them still steps the guns, and
  `#app:has(.qset:active)` makes a press there the pointer's, not a shot. Each preset is rules
  `#q…:checked ~ #app …` on just the elements it changes. med: two levels of portal views, a still rim and a still lid. low: one level,
  a quarter of the windows' pixel budget (`--qwa` in `K`: as `WMAX` 2), a still rim and lid, no ripple, body shadows or
  textures (the platforms' shade on the bodies stays: it costs the render nothing). min: no portal views (the lids stay shut), no rim, no baked lighting,
  and the bodies unshaded with none of the shade's work left (gen.py "Quality min: …"): each `NSH<i>` is taken out of its
  body's awake rule on `#L0` into a rule `#qmin:not(:checked) ~ #app #L0` of its own, the readers' lists drop the `SH<i>`
  read-backs, the register cells holding only `SH` registers are `display: none`,
  the wrappers lose the `--ls` animation, and the faces (ghosts' too) and discs get the unshaded colours. Leaving min, an
  animation of `--rq` on `#ts0` (0.5 s, inherited down to `#LW`, which those rules query: `style(--ac<i>: 1) or
  style(--rq: 1)`) recomputes every body's shade, asleep or not; without it a body that slept through min came back with
  its start shade (`tools/quality.js` puts box 4 asleep under the island with a lit start shade to check it). Measured on
  the bodies tumbling under the island (`experiments/shadecost.js`, 10 rounds, interleaved, unleased, load 3-7): min
  0.995x style per pass (IQR 0.92-1.03), high 1.00x; under min the box faces restyle 15.4 times per pass instead of 17.7
  (`tools/restyled.js`). A hidden level
  is `display: none`, so its copy of the room is never styled. Style per pass walking (`tools/walkcost.js` through
  `ab.js`, 8 rounds, interleaved, unleased, load 10-13), against high: med 0.96 (IQR 0.92-1.03: the third level's
  copies are already light), low 0.81 (0.74-0.87), min 0.55 (0.52-0.58). The physics is the same in all four (its rules
  run every pass; only a rebuild changes them), and the state doesn't persist (a reload is high).
- **HUD.** The gun and the weapon bar (names only, each unselected one in its gun's colour) are drawn inside `.view`
  (they read the weapon there); reset is grid cells laid over its tile; the tractor beam hangs off `#L0`, which
  has the held body projected onto the screen (`Ngsx`, `Ngsy`). None of it changes per frame:
  - the gun kicks on a press (a transition of `translate`/`rotate`, fast in, slower back) and dips and comes back up on
    a gun change (`--wpr` picks one of three identical animation names, as the portals' birth does with `--np`);
  - while the cursor is in a turning zone's outer band (the cells with arrow cursors), that edge of the view glows with
    a chevron (`#app:has(.gr .zl:hover) .zhl`…): restyled only when the hovered band changes; none on touch.
  - (A per-pass value of `.view` read anywhere in `.hud`, by an explicit inherit or a style query, makes every walking
    pass restyle the boxes' faces and the windows' walls, ~1.6x the restyles; a leaf directly in `.view` reads it free.)
- **Click to play** (`.fz`, ui.css). The keys reach the game only while `#app` has the focus, and Chrome's `:focus`
  also needs the window to be focused and active (Blink `SelectorChecker::MatchesFocusPseudoClass`:
  `FrameIsFocusedAndActive`), so switching windows shows the layer and switching back hides it. Without it (after a click outside the page or a switch to
  another window) a layer over the game says so. A press on it focuses `#app` (a button takes the focus on a press)
  and is the pointer's, like the quality picker's (`--mph`, not `--kbh`), so its click, which toggles
  `#jp` like Enter, is no gun change, and the press is no shot (it's outside the grid). It
  stays up while pressed, and 0.4 s after the focus comes back (`visibility` by a delayed transition): coming back
  from another window by a click, the window's focus returns before the press is hit-tested, so without the delay
  the press went through to the grid and fired. `tools/focus.js` checks both ways back. On touch
  it never shows (no keys).
- **Portal light** (`gen.py` "Portal light"). Each portal tints the face it is on: a `::before` over every room face
  and platform top holds two radial gradients (A's, B's), placed from the portal's centre (`--cAx`…, inherited, so they
  change only on a shot) in the face's own box, as strong as the portal is on that face (its surface code and, on a
  platform's top, its platform). It's above the lightmap. The place is multiplied by that strength's 0 or 1, so a face
  without the portal keeps the same background when it moves, and isn't painted again. Static paint: only the faces a
  portal leaves or lands on repaint, and
  `tools/restyled.js` shows none of them restyling while walking.
- **No sound effects**: removed as not worth their cost; how they worked and how to bring them back: `docs/SOUND.md`.

## 5. Cost

All interleaved A/Bs (`../shared/js/ab.js`), unleased, on a loaded shared machine: read ratios, not absolutes. The
per-feature costs are in §3-§4 beside each feature.

- **Where a walking pass goes** (2026-12-23, after §3 "What each pass computes"; `tools/stepab.js`: the same frames in main's page
  of that day, in it again and in the new one, thread ms of each frame as a ratio to main's, ± two standard errors; on a cloud VM
  with nothing beside it):

  | scene | style | main thread | main again | elements restyled a frame |
  |---|---|---|---|---|
  | walking | 0.65 ± 0.03 (11.3 → 6.7 ms) | 0.73 ± 0.04 (14.1 → 9.7 ms) | 0.98, 0.99 | 228 → 85 |
  | walking with a rift gun | 0.61 ± 0.03 | 0.70 ± 0.03 | 0.99, 1.01 | 228 → 85 |
  | turning (`look`) | 0.61 ± 0.02 | 0.71 ± 0.03 | 1.00, 1.01 | 185 → 65 |
  | walking, both portals open (`two`) | 0.56 ± 0.02 | 0.63 ± 0.03 | 0.97, 0.97 | 301 → 150 |
  | strafing before two windows (`corner`) | 0.57 ± 0.03 | 0.66 ± 0.03 | 0.99, 0.98 | 299 → 147 |

  With the solver's changes of the same day as well (3e004f8, the same VM; style, main thread; main again 0.97–1.03): walking 0.59,
  0.66; turning 0.54, 0.65; both portals 0.53, 0.61; the corner 0.58, 0.66; a rift gun 0.62, 0.70; a box held 0.57, 0.64; every
  body dropped over two portals 0.74, 0.77; the min preset, walking, 0.56, 0.64; walking at 20 Hz, two steps a frame, 0.77, 0.81. In real
  time, main thread per second of game time (`lowend.js`' `pergame`): 0.71 (0.66–0.77) at high, 0.79 (0.78–0.82) at min on a
  CPU four times slower (main again 0.99, 1.05).

  The page of 2026-12-24, after the cells' own scrollers and the locks' last rules (§3): walking 0.62 ± 0.03, 0.70 ± 0.03; both
  portals 0.57, 0.65; the corner 0.57 (such a VM, main again 1.00–1.02); turning 0.61 ± 0.03, 0.72 ± 0.04 (here, 0.99, 0.98).

  (The table: the page of 9823ffc: `#LT`'s own cells weren't locked in it, 8 elements a frame more than now.) Style passes a frame: 3 at
  most instead of 3.7 (the fourth: a register that rounding had moved). Step by step, walking, style (this machine, A/A 1.00 ±
  0.04): the levels and cells locked on the pass that writes nothing 0.82, a sleeping body's cells too 0.76, the readers by what
  moves 0.66, the animations on elements of their own 0.56, `#LT`'s own registers and the portals' frames 0.51. A click restyles 835
  elements in the ~36 frames around it instead of 2003 (the whole page three times), a rift shot 3394 instead of 7654. Standing still
  the locks first cost more than they saved, 1.15 ± 0.03 of main's main thread (main again 0.99): they opened and closed on every
  frame. With everything asleep and the view still they stay open now (§3): 1.03 ± 0.02.
  What's left of a walking frame: in the first pass `#LC`, `#LT`, the levels and the player's cells (45 elements), in the second the
  player's reader, `#LS`, the camera and the balls' discs, which face the eye (31); with a portal in view ~40 more, 17 of them in
  nested copies. Not done: the bodies' wrappers (`.w<i>`, `.dw`) are animated and have declarations of their own, worked out twice
  while the body moves.
  An element's restyle costs the same with 0 or 12,000 unused registered properties. A rift shot's landing test is computed on the
  shot's pass alone (`--ps`).
- **Throughput** (`walkab.js`, units walked in 1 s of real time's 380; software compositing): the lab 206, rooms 67
  (after tiles and window culling; by preset, rooms before culling: high 68, med 91, low 122, min 200). The compositor
  draws ~4 ms of cc work per frame for rooms' 168 faces in up to 7 copies. Frame rate tracks the compositor's draw, not
  style: rooms idles at about half the lab's fps at the same style cost per pass.
- **Platforms** (§3 "Platforms"): per platform, walking ~0, all bodies moving ~0.5%, a floating one ~0.3% with the rift
  gun selected; per small floor block the rift ray and fit ~0.7% with the rift gun. The page grows ~28 KB per platform.
- **Levels** (`levels/rooms.css`: 41 blocks, 168 faces drawn, 3-5 slots per body) against the lab, style per pass:
  walking ~1.02×, a rift gun ~1.2×, all bodies moving ~1.45× (`#LW`'s near tests and `#L0`'s slot rules: 19-24% each
  of a pass, slot names cut `#L0` to 12%).
- **Runtime blocks** (§3, the playtest page) against the same level with its blocks as numbers: walking 1.11×, all
  moving 1.12×, idle the same; the lab with `RTB=10` 1.10× (3 slots per body against 2, and a `var()` where a number
  was). The page is 2.7 MB (2.1 static); the lab with `RTB=10` 3.5 MB.
- **Software compositing vs a GPU**: in software (the harness's `--disable-gpu`) any layer that changes every frame
  costs a full redraw (25–40 ms at 1280×720), so the rim's per-frame turn costs roughly a fifth of the walk's speed;
  textures and supersampling were within the noise. On SwiftShader (`GPU=1`) textured walls are what's expensive (the
  GPU process is the bottleneck). Not measured on a real GPU (none on this machine).

**Slow devices** (2026-12-16; `experiments/lowend.js`: fps, physics speed, where each second goes, and `pergame`, the
renderer main thread's CPU time per second of game time, which is what a device needs to keep real time: thread time,
so load inflates it less than wall time). Interleaved, unleased, load 6-19 from other sessions' browser jobs.
- The main thread is the limit on every path tried. Under min, walking in the lab, style is 70-90% of it (~6.8 ms a
  pass when quiet), about 60-65% engine (`#LT` 0.63, `#LS`'s read-backs 0.64, the register cells 0.94, `#L0` 0.52, the
  levels) and 35% drawing; layout, pre-paint and commit are ~5 ms a frame. With CDP CPU throttling ×4 (a slow
  phone's main thread): 16 fps, physics at 0.37× real time. Physics speed is the style passes a second ÷ RATE, so
  only a cheaper pass or fewer passes per game second help. In the lab with no portal open, min costs what high does
  (no windows to drop): its 0.55× is against high with portals.
- **RATE 60**, every page's since 2026-12-22 (`RATE`; 90 before; for a time only a separate page's, `/lite`):
  pergame 0.75× of RATE 90's under min (6 rounds, IQR 0.64-0.87; A-vs-A 0.96), so a slow device runs ~1.33× faster in game time at the same fps, and a 60 Hz one runs a
  step a frame instead of 1.5. It needed only the sleep test scaled with the step (`SLEEP_K`, `SLEEP_DX`,
  `SLEEP_DA`, now in css-physics's `src/solver/settings.py`: the same 0.5 s and speeds at any RATE, unchanged at 90) and the tools told the page's rate (BODYINFO
  `RATE`, `SLEEP_K`; `tools/lib.js` `rateOf`, `sleepK`). Passing at RATE 60 in Chromium: smoke 19/19, plats 16/16,
  carry 4/4, ghost 1/1, quality 10/10; in Firefox smoke 18/19 (transit, at 24% of real
  time: the harness let go of the key by the wall's clock, before the player had reached the portal; it holds it by the
  physics's clock since 2026-12-22, and passed 3 of 3 at load 78). Firefox runs one step a frame, so RATE 60 is real time there at 60 fps.
  **RATE 45** sinks the stack (box 2 from y -61 to -27 into box 1 over 6 s; css-physics found the same,
  `../../css-physics/docs/HISTORY.md`): it needs a solver that holds stacks at big steps (the soft step).
  Also passing at RATE 60 (2026-12-22): the rooms level (wallportal 6/6), the playtest page 14/14, the show 16/16, apart
  4/4, winmask 2/2; with high, pergame 0.75× too (6 rounds, IQR 0.64-0.82); touch 32/32, editor 33/33,
  innerwalls 10/10; Firefox smoke 19/19.
  A min-only build isn't worth a page of its own: with the portals' views left out (`REC=0`: 2,100 fewer elements), the
  same size gzipped (591 KB) and pergame 1.02× of the whole page's under min (IQR 0.86-1.26: no difference above the noise).
- **RATE 60's pacing** (2026-12-22; `experiments/pacing.js`, the page's clock moved by hand, 0.2 ms of noise): a step
  was due at half of one banked, at RATE 60 exactly a 120 Hz frame, so which frames stepped was random (11010101101…,
  1.25× real time): the picture jittered. It's due at 3/4 now (`solver/clock.py` `due`): one
  a frame at 60 Hz, every other frame at 120 Hz, 1.00× both. RATE 90 (half a step still): 1 or 2 a frame at 60 Hz (1.10×), one
  a frame at 120 Hz (1.33× real time: the bank drops what a step overspends). So on a 120 Hz screen RATE 60 moves on half
  as many frames as RATE 90. With the support patches (../../css-physics/docs/HISTORY.md "Stability")
  resting boxes hold at RATE 60 as at 90: 32 boxes placed at rest, sleep off, 6 s of game time, moved at most 0.7 px at
  either rate (before: 20 of 32 moved over 2 px at RATE 60, the worst 70 px).
- **Stacks at RATE 60** (2026-12-22): the lab's four boxes stacked in index order sank into each other, the top one by
  16.2 px; 0.35 px with the solver's `STANDS` (`../../css-physics/docs/HISTORY.md` "RATE 60").
  With it the push-out became css-physics's 90 px/s (60 before). Of invariant seeds 1-40, 29 scenes fail with that
  against 32 at 60 px/s, but two end with a box still moving after 12 s against none (seeds 9 and 40, `drop`; in seed 9 it
  is wedged between two platforms). Closed 2026-12-23 by the platforms' edges and corners and `KEEPS` ("The slot's contact"
  above): of seeds 1-50 one scene fails, 3.6 px into the floor for a step (`tools/invariants.js`'s header).
- **Render scale** (`experiments/rs50.css`, a dead end on this machine): the scene drawn into a half-size surface
  and scaled up. A surface is drawn at its layout size only if its path to the screen has perspective that survives
  flattening (cc `UpdateSurfaceContentsScale`): `.view`'s `perspective` on a flat child's 2D scale doesn't (flattening
  drops the z terms); a 0.01° `rotateY` does. The scene's quads then cost ~1 ms instead of 16.6 per frame in software
  compositing (`experiments/drawsplit.js`: `SoftwareRenderer::DoDrawQuad`), but the stretch is now a perspective quad
  over the screen, ~9.5 ms on Skia's perspective path: 18.1 → 11.8 ms a frame at 1/4, no gain at 1/2. With GPU
  compositing (`GPU=1`) the compositor took ~1 ms a frame and the main thread was saturated, so it changed nothing.
  It could still help a fill-limited GPU at a high device pixel ratio: not measured on one.

## 6. Limits

- Chrome, and Firefox 162+ (§7). Not Safari: the page runs there on Firefox's fallbacks, far too slowly to play (§7, WebKit).
- The room is six planes and the platforms are axis-aligned blocks (finite planes): no slopes, nothing that moves;
  inner walls are blocks (`levels/rooms.css`): a portal goes on one only if the level marks it `--portal: 1`, and a body
  thrown up into a doorway's lintel passes up through it (blocks are one-way from below) and is pushed out sideways. Portals go on the room's six
  surfaces and on platform tops wide enough (not on their sides, nor the
  ledge). Two portals facing up (the floor, a platform's top) keep a body bobbing between them until it rests half in
  each, the player too (§3, gravity through a portal); the view stays on the side its eye is on. A body balanced past a platform's edge (its
  centre off the top) falls: the top only holds centres over it; for the same reason a plank laid across a gap
  between two platforms, its centre over neither, falls through (`tools/plats.js` doesn't test it). No point may be
  within reach of more than 8 platforms (the slots).
- One mouse button: the tractor's pick and launch are one click each; there's no gentle drop (switch guns to drop).
- The rim is approximated: a box's corners against the surface around the hole and two points of the edge (nearest the
  centre and opposite) against the body, while its centre is over the hole; a box's edge can still cut through the rim
  between them, and a body whose centre is outside the hole rests on the surface whole (its overhang held up). Within
  24 of the floor a wall portal's rim gives way (sliding in along the floor works, as for the player).
- Three levels of portal views, then a disc; nothing but bodies interacts across a portal (contacts don't reach through it; a body halfway through is drawn on its own side only: the far side's window shows its near half from behind).
- Keyboard: no letter or number key can be read (see §2). Two arrows can't be held at once (only the last pressed
  repeats; there's no keyup in CSS), a tap moves ~85 units (the latch can't tell it from a hold for 0.65 s), and an
  arrow stops ~0.25 s after its release, so stopping on a small spot takes care. Enter stops a held arrow's repeats:
  press the arrow again. A repeat delay longer than ~0.6 s shows as a short slowdown. Page Up/Down
  scroll too (they walk); Home/End jump the scroll.
- The wheel: 300 slots each way from the start (300 notches more down than up and the wheel stops stepping). A
  trackpad's flick snaps to one slot.
- Mouse: no pointer lock, so the view turns only while the cursor is in a zone at the screen's edge (no flicks), at
  most 2.4 rad/s; the aim moves in 10 px hover cells.
- Touch: the disc goes to where a thumb lands at once, but a lone finger's moves reach the page only once it is ~15 px
  from there (the touch slop; not with a second finger down). Chrome only: Firefox's touch is untested.

## 7. Firefox

Runs in Firefox 162+ (the stable release since 2026-12-08), checked in Playwright's Firefox 162 (headless, Linux):
`BROWSER=firefox node tools/smoke.js out/cascade.html` passes 19/19. Older Firefox lacks what the page leans on: typed
arithmetic (158), scroll-driven animations by default (159), and style queries re-matched after an animation changes
the container (157 kept a gate's first result; right in 162, `../../bugs/`). **Chrome is untouched**: everything
Firefox needs is in blocks a browser with `if()` and `scroll-initial-target` drops (a false `@supports`: Chrome parses
the block, and its rules never reach the rule set). Remove those blocks and the page is main's, except comments, whitespace
and the unsupported-browser line's wording.

| Firefox (162) | What the page does there |
|---|---|
| No `if()` ([1981485](https://bugzilla.mozilla.org/show_bug.cgi?id=1981485)): 140 declarations in the lab (the engine's decode tables, cssgraph's `table`/`cond`, the owner names, the faces' and windows' `display`, the animations a flag picks) | `src/ffcompat.py`, run by build.py on the finished CSS, writes a fallback after every rule with one, in `@supports not (top:if(else:0))`, and fails the build if it can't: numeric `if()`s become arithmetic (`style(--f: v)` is `1 - sign(abs(f - v))`); a keyword picked by a flag the parent has becomes `@container style()` rules; one picked by the element's own flag (`--wof`, `--nof`, `--bk`) moves to its children; the owner names `--A<i>` follow `--ac<i>` on `#LW` (a parent's flag) and are always on on `#L0` (every body's gates evaluated there, as css-physics does); the platform slots' names (levels with more than 8 blocks: `--yn<s><i>`, an `if()` on the slot `--sl<s><i>`) take the parent kind too: with names, gen.py computes the slots on `#LM`, `#LW`'s parent, in both browsers (the same rules one element up). Chrome parses what's inside a false `@supports` (and a `<style media>` that doesn't match, a `<link media>`, an `@import … supports()` sheet: it fetches and parses all of them; even a comment costs ~22 ms/MB to tokenize, rules ~30), so the blocks' size is load time there, and ffcompat keeps them short (a switch on one flag is a sum, each condition once; a 30-byte prelude): writing #L0's slot rules again gated by `style()` made rooms 5.5 to 7.2 MB and its load 1.19x; a paused animation per slot naming it (its frame picked by the slot) came a pass late in Firefox, and bodies fell through platforms. Now the Firefox blocks are +16 KB on the lab (0.8%), +42 KB on playtest (1.4%), +135 KB on rooms (2.5%): ~0.5, 1.3 and 4 ms of load at that rate, at or under the A/B's noise; per frame, nothing. A new keyword `if()` needs its flag in one of ffcompat's kinds |
| No `scroll-initial-target` | the initial scroll position snaps to a scroller's one snap area: the root snaps to `#origin` and the wheel to `.mid` (its slots not snap areas yet), and 0.5 s in an animation turns the root's snapping off and the slots' on (ui.css) |
| A length of 17,895,698 px or more is `auto` ([1205604](https://bugzilla.mozilla.org/show_bug.cgi?id=1205604)): the scroll range ended at `#origin` | its own range: 448 rows of `YP` (±806,400 px: ~17 min of one arrow held at Firefox's ~760 px/s), the timelines' iterations to match (gen.py `SROWS_FF`) |
| Timelines lose precision with their iterations: at 8M px `--wk` read 0.21 at the middle (0.065 at 888 rows), above the latch's eps (0.05); the snap to the middle comes after the first pass (at scroll 0), and the latch took it for a press: a walk at load | 448 rows: 0.0008 |
| Space doesn't make a button `:active` ([68851](https://bugzilla.mozilla.org/show_bug.cgi?id=68851)) | left: CSS can't tell Space's release, which clicks `#app`, from Enter, so Space is the next gun too |
| Scroll-driven animations update stale timelines only at the next frame ([2048416](https://bugzilla.mozilla.org/show_bug.cgi?id=2048416)) | left, as in css-physics: one physics step a frame (real time from 60 fps up) |
| 3D planes that intersect are drawn in document order | left (a platform's near face can draw over another's) |
| The level editor (`editor/gen.py`): 591 `if()`s, 381 of them keyword picks in hand-written rules (a digit shown, a knob, a stepper's buttons, a piece hidden while it's out) | ffcompat with the editor's kinds: every flag is the parent's (the stage that computes it is an ancestor, and its value inherits), except in `FF_OWN`'s rules, whose flag is computed on the element itself by its slot class (`.ph.s4` reads `--on`, which `.s4` computes from the latch `--Db4on`): one rule per slot, `sel:where(.s4)` (`:where()` keeps the specificity), asked of the parent, which carries the latch. Firefox has no range style queries (`@container style(--v < 0)` never matches): a range in a parent-kind condition is a 0/1 helper `--ffr<n>`, registered in the Firefox block (an `@property` there: Chrome drops it) and computed on the selector's first compound (`.n` of `.n .m`). editor.js's first check (Chrome, CSSOM) fails a keyword `if()` that reads a flag a rule computes on its own element, unless `FF_OWN` lists the rule. The blocks are +141 KB (724 KB in all): Chrome's load 1.07-1.09x (A vs A 1.02; the same bytes as a comment: 1.06x, so it's tokenizing), nothing per drag. A Firefox-only `<link media="(-moz-device-pixel-ratio)">` wouldn't block Chrome's render, but it relies on a deprecated feature, and every fallback would come after rules that override it now (the touch layout's `.kn{display:none}`) |

The harness: `BROWSER=firefox` on any tool built on `tools/lib.js` that needs no CDP (smoke, plats, carry, ghost,
apart, quality, focus, keys, wincull, wallportal, facecull, innerwalls, show); not the tracing, screencasting or
touch ones; and editor.js and playtest.js (both pages in Firefox: `lib.js` `setClip` writes the clipboard from a click, which
is the only way Firefox lets a page write it, and `copied` reads a copy as the selection, because a clipboard read shows a paste menu there). `FIREFOX=/path` picks the build, else the newest in `~/pw166/browsers` (Playwright 1.66's Firefox 162,
installed beside the image's 157: `PLAYWRIGHT_BROWSERS_PATH=~/pw166/browsers PLAYWRIGHT_SKIP_BROWSER_GC=1 npx
playwright@1.66.0 install firefox`), driven by css-physics's Playwright 1.64. Physics time counts one step a frame
there (`lib.js` `STEPS`).

### WebKit: how far it gets

Not supported, and no port is started: this is what one would begin with. `BROWSER=webkit WEBKIT=27.3 node tools/smoke.js
out/cascade.html` runs the page in the WebKit that stands for that Safari (`../../shared/webkits.py` has 26.0 to 27.3 and trunk;
the tools that need no CDP, as for Firefox). What was written for Firefox holds there too, with `if()` (27.3) and without:
ffcompat's arithmetic and container rules, and the start position by snapping (no `scroll-initial-target`). In every build the
page loads and the room comes to rest as in Chrome. All of smoke's checks pass in 26.4 and 27.3 (2026-12-24; `scale` is skipped,
for want of a flag); none has been run in 26.0, 26.2 or 27.0.

**What `#LS`, `#LC` and `#LT` take with an explicit `inherit` has an inherited copy in WebKit** (gen.py `take`: `--Q…`, in a
WebKit block; css-physics §7). Up to 27.2 the child keeps the first value for good; from 27.3 on, trunk too, the property follows and
what a `calc()` on the same element makes of it doesn't ([325900](https://bugs.webkit.org/show_bug.cgi?id=325900)). Without the
copies no arrow walked and the wheel picked no gun. So write such an `inherit` with `take()`.

What stands in the way:

- **Speed.** Timed only on a busy machine: the physics at 40 to 55% of real time in 27.3 (~32 ms for one style recalc) and 35% in
  26.4.
- **`:hover` stands still while a mouse button is down** ([195832](https://bugs.webkit.org/show_bug.cgi?id=195832)), and the aim is a
  grid of hover cells: a press that moves aims at the middle of the view. A click that stays in its cell is right.
  css-physics had the same (a dragged body flew to the middle) and reads the mouse with a slider there
  (`../../css-physics/src/webkit_mouse.py`).
- **The room's two side walls aren't drawn** in the builds for 26.0 and 26.4; from 27.0 on they are. Cause not found, and it may be
  these Linux builds' compositor only: Safari's is Core Animation.
- One physics step a frame, as in Firefox.
