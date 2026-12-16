# How { Cascade } works

A first-person physics sandbox in one static page with no script: walk around a room with platforms at
several heights, carry and launch its boxes and balls with a tractor gun, and open two portals with a rift gun that bodies (and you) pass through. `src/gen.py` generates
the engine (CSS + markup), `src/build.py` wraps it with `src/page.html` and `src/ui.css`.

## 1. What comes from where

| Part | Source |
|---|---|
| State in layout, read back through view timelines (registers), the clock and time bank, two steps per frame | css-physics, unchanged (`../../css-physics/docs/ARCHITECTURE.md` §1) |
| The solver: predict, broadphase, box/box SAT, sphere/box, the Gauss–Seidel batches, split impulse, friction, sleeping, digests, owner-named gates | css-physics's `src/rigid3d.py`, the module its `gen3d.py` runs too: `gen.py` builds the model and calls the stages (`broadphase` with a `plane_mask` hook for the portal holes, `contacts`, `final_state`, `lower_model`; solver/ray.py's `ray_cast` with the player skipped) and the emit/render helpers, all on cssgraph (`shared/py/cssgraph/`), as `gen.py`'s own values are; `rigid3d.css` has the page CSS both use |
| Pointer from hovered grid cells, the press as `:active`, the pick ray cast (sphere and box slab tests), the hold blocks per body, the body renderer (pose props, explicit inherit, face lighting) | css-physics |
| Decoding a small integer code with one `if()` (a portal's surface into its frame, quaternion and yaw: `decode()` in `gen.py`) | js-minus-js's instruction classes, which pick results with `if()` on `--op` |
| An input edge latched in a register and consumed on the first live pass (`AP`, `QS`, `WS`, `WP`) | the frame-locked registers of js-minus-js's editor scan (`--rbtp`, `--rbsc`) and css-physics's `GI` latch |
| The platforms' baked shadows and ambient occlusion (`src/bake.py`) | new here |
| Arrow keys as root scrolling, the gun wheel, the player body, platforms as finite planes, the FPS camera, the tractor and rift guns, portal holes and teleports, the portal windows | new here |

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

- **Space does nothing.** It was the forward walk (the one exact hold), then a double-tap jump, then the next gun,
  then (2026-12-05 to 2026-12-16) the jump; the jump is gone, and a platform's top is reached through the portals
  (from a ceiling portal over it). Its hold still reaches CSS (`#app:active`), and its release clicks the button, which
  toggles `#jp` like Enter: so Space's and the pointer's press are `--kbh` and `--mph` on `#app`, held 0.12 s and
  0.3 s past the release by a delayed transition back to 0 (none on the way up), and a popover flip while either is
  held is no gun step. (`#LT` reads the keys on live passes only: on a slow page a short press fell between two of
  them, and its release's click passed for Enter.)
- **↑ ↓ are latched.** A scroll-driven sawtooth on `.ptr` reads the root scroll (`--wk`: 0–400 per 400 px
  vertically); on `#LT`, where the clock is, a latch keeps it in registers (`K`: the scroll seen, `S`: the direction, `L`: the last pass the scroll moved, `R`: the run's start). A
  run of scrolling sets the direction at once. A run shorter than `RUNMIN` (0.25 s) is a lone press that may become a
  hold: kept until `BRIDGE` (0.65 s) after it started, which covers the repeat delay; once repeats keep the scroll
  moving the latch lets go `RELEASE` (0.06 s) after it stops (Chrome's smooth scroll adds ~0.15 s). Speed is full once
  repeats confirm the hold; before that it is capped at 0.6, so a tap moves ~85 units. `--fW` (↑ ↓: walk), −1…1.
  **← → strafe** (`--fX`): a latch of their own on the root's inline scroll (`--yaw`, a sawtooth of `YP` px per
  2π, from the scroller's left/right; gone 2026-11-29, back 2026-12-05). Only the last arrow pressed repeats, so the
  OS gives no diagonals: a second arrow ends the first's repeats and its latch lets go. Measured with a keyboard-like 500 ms repeat delay (`tools/keys.js`): motion from 40–70 ms after
  the keydown, no pause, stops ~250 ms after the keyup.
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
  are `ZX` = 400 view px at the left and right and `ZY` = 220 at the top and bottom (until a first cut of 120 and 70 left
  too much dead zone): `#LT` turns `YT` up to `SPIN` (2.4 rad/s) at the edge, and `ptd` tilts the
  pitch `PT` (a register written from LF, between `PMIN` and `PMAX`: 75° down, low enough to put a floor portal under your feet, 40° up) up to `PSPIN` (1.2 rad/s), each
  ramping up from 0 at the dead zone's edge, so near the middle it turns slowly. The cursor goes back to the middle to stop, and leaving the window stops a turn
  without moving the view (the hover drops; it used to snap the look to the centre). Build.py tags the cells
  in the zones' outer band, where turning is fast (120 and 70 px: `zl zr zt zb`), and ui.css gives those resize cursors,
  the rest a crosshair. Reset sits in the bottom zone: pointing at it doesn't tilt (`--nz`, `#app:has(.gr .q:hover)`);
  it is part of the grid (cells tagged `qr` by build.py), so pointing at it keeps the hover. Walking and strafing follow the view's yaw (`yt`). The
  camera is two elements: `.look` (the pitch, `PT`) around `.cam` (`YT + YP` and the eye); both pass the eye down with
  explicit `inherit`. (Until 2026-11-29 the look followed the pointer, ±69° across, with an edge band to keep turning:
  moving the mouse to turn took it off the screen.)
- **Press:** `#app:has(.gr:active)` gives `--att` (not on reset's cells).
- **The press edge** `pe = att × (1 − AP)`: `AP` takes `att` on live passes only (written from `#LT`), so the first
  live pass of a press acts once (pick, launch or portal shot).

## 3. The engine (what changed from css-physics)

- **The player is body 0**, a sphere (r 22, four times the density). It sleeps like any body, and walking wakes it
  (its `aw` adds the walk latches, read on `#LS` as `SWl`/`SXl`, and on touch the move pad, `THl`). Its predicted velocity eases toward
  `--fW × WALKV` along the facing; faster than walking (a portal exit) it keeps its momentum and steers only 2% per
  step until it has slowed. Its spin is zeroed: it never rolls.
- **On the ground or in the air.** `gnd` (L0, from the current state, so it needn't wait for this step's contacts): the
  player is on the floor, on a platform's top, or near a body below its centre while hardly moving up or down
  (standing on a box). In the air (a fall, a portal's exit) the velocity is kept, and the walk only steers it by
  `AIRC` (3%) per step. There's no jump (removed 2026-12-16: `jb`, `JUMPV` 580, ~105 units up, a press kept `JBUF`
  0.2 s before landing).
- **Platforms** (`PLATS` in `gen.py`, the level's `lv-block` rules: `levels/*.css`, read by `src/level.py`, format in
  `levels/README.md`; the lab's: a step 60 high, a block 130, a ledge along the back wall at 220, an island at 170) are
  axis-aligned blocks. Walls between rooms are blocks too (a doorway: the two sides and a lintel). The solver doesn't test every body against every platform: each body has a few
  platform slots, plane groups `Pa`, `Pb`, … (`SLOTS`), filled per pass with the platforms it is near.
  - *Near* (`sl_near`, on `#LW`, above `#L0`, from the state read back on `#LS`, for awake bodies only): the body's
    centre within the block grown by its bounding radius + `NEARM` (30: more than a step's travel at the speeds bodies
    reach). `--sla<i>` is the highest-numbered platform it's near (1-based, 0 none), `--slb<i>` the highest below
    that, and so on: a term per platform in each slot's prop.
  - *The slot's face* (`plat_face`, given to the solver as `M.DYN`; `rigid3d.broadphase`/`contacts` take its normal
    and depth as props): `#L0` declares it from one rule per platform, `@container b<i> style(--sla<i>: k)`, with the
    platform's numbers written in. The face is the top while the body's centre is over it and above it (2 units of
    slack), else the side it is furthest out past (an x side or a z side), while the centre is below the top, above
    the bottom (bottom − R), within the face's extent plus half the body's radius, and no more than `PDS` (30) inside;
    `plane_mask` switches the group off when neither holds. An empty slot declares nothing: its props are 0, the
    group off. So a body under a ledge passes up through it and lands on it (a one-way platform). The rules name the
    body's container (`#LW` carries `b<i>` while body i is awake), so an asleep body's are rejected by the name.
  - *How many slots*: per body, as many as platforms it can be near at once, the most blocks grown by its margin
    that overlap at one point (`NSL[i]`, computed at build; 2 in the lab: the step and the block; a stair of 60-deep
    steps needs 4, a doorway 3; the plank, R 70, more than the player). The build prints them; `NSLOT` is the most.
    Each slot is a plane group per body (about what a platform used to cost), so spread platforms out rather than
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
    instead of a plane group per body (~50 props on `#L0` and rules on the solver's levels; until 2026-12-06: walking
    went ~8% dearer per 4 platforms, all bodies moving ~2.5% per platform). The player's ground flag (`gnd`) reads
    the slots' tops (`zs<s>g0`). `tools/plats.js` checks bodies on and against every platform.
- **Portals on platforms.** The rift gun's ray is slab-tested against each platform (3 props each: the reciprocal of
  the ray's direction and the entry and exit planes' terms are computed once per axis, `piv`, `pro`, `pgn`, `pgf`;
  on the shot's pass only; while the game had sound it ran every pass a rift gun was held, `docs/SOUND.md`). If the nearest platform is nearer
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
  (Until 2026-12-06 a portal on a platform's top showed the floor under it in the other window.) On the playtest page
  (RTB) the blocks are known only at runtime, so the same test runs per pass on each window copy's `.room`: a face's
  flag is 1 when its farthest point along the far portal's normal is within 0.5 of its plane and that portal is on a
  block (66 registered `--bh…` integers per copy, from the `--lb…` slot values; walking 0.99x, interleaved, unleased).
  Until 2026-12-16 it hid only the portal's own face there: looking into a room-wall portal paired with one on a pasted
  wall showed the wall's far side and the blocks behind it over the view. `tools/playtest.js` checks it.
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
- **Portals stay whole.** A portal is clamped to stay whole on its surface: a wall portal at most touches the floor (it
  used to sink 30 into it so the player's centre fit; a centre now fits within ±34 of the portal's middle).
  **Snapped to the ground** (2026-12-16): a wall portal whose bottom lands within `PSNAP` (48) above the floor snaps
  down onto it (`phy`); on a block's side, onto the floor if the block stands on it; on a wall over a platform against
  it (the ledge), onto its top (`psn`, `psy`, before the slide below). The player passes a wall portal only with its
  centre (22 up) inside the hole, so a lip of 22 or more stopped it for good once the jump was gone, and even 10 left
  ±26 to aim for (smoke's `snap`: floor to ledge through two snapped portals; it failed before, at a 32 lip). Where a
  platform stands on the surface hit (the step and the block on the floor, the ledge on the back wall: `OBST`), the
  portal slides to the nearest edge of the platform's footprint grown by the portal's half-size, in two rounds: each
  finds the first footprint the centre is in (`poj<r>`, a term per footprint) and slides out of it, its bounds looked
  up by `if(style(--poj<r>: j))` (`po<r>…`; until 2026-12-06 a chain of 11 props per footprint); if it then still
  overlaps one (the step and the block are 50 apart) or has left its surface, the shot is blocked (`prf`, into
  `pbk`: nothing moves, no opening replayed). A portal on a block's face (a top, or a side that takes portals) is kept
  clear the same way of the blocks against that face (a block standing on the top, the step against a wall's side;
  `block_obstacles`, `BOBST`: the blocks against a portal face, worked out at build, none in the lab; on the playtest
  page every slot, its touch tested per pass): on a side, a portal whose bottom lands within `PSNAP` above such a
  block's top rests on it (`pks`); then two rounds out of any such block's grown footprint (`pkj<r>`); still over one, or
  off the face, the shot is blocked (`pkk`). Each block's grown footprint is a prop (`pkg<j>…`), the touch folded in as
  an empty box: inlined, the pass was ~60 KB of calc and walking with a rift gun on the playtest page 1.12x; now
  1.03x (1.02x without it; 12 interleaved rounds, unleased). Until 2026-12-16 nothing did: a portal on a wall's side overlapped the step
  against it, and the player walking out of it was pushed back into the hole and sent between the two portals for
  good. Then the other portal: on the same surface (and platform) two portals
  overlap while their centres are less than 2 apart in half-axes (PW along t, PH along b). The new one is pushed straight
  away from the other until they touch (`RSEP` 2.02), clamped to its surface; if the clamp on one axis brought it back
  (low on a wall, the push down meets the floor), it slides along the other axis instead, to the side: the aim's way,
  or the other way if that leaves the surface (a narrow block side with the other portal on the floor, aimed level with
  it, slid down into the floor and was blocked though there was room above, until 2026-12-16); if it still overlaps,
  or now overlaps a platform (or a block against the face), the shot is blocked (`pob`, into `pbk`). `tools/apart.js` shoots onto the
  other portal's middle, just below it, and onto a floor portal.
- **The eye out of a ceiling portal.** The eye is `EYE` (50) above the body's centre, so out of a ceiling portal it
  would be up to 50 above the ceiling, behind that portal: its window then got a perspective of a few px, drawn right
  under the eye (the "stretch"). The eye stays `EYEC` (4) below the ceiling (camera and aim ray), and a portal's
  window, rim and fill are hidden while the eye is well behind its plane (`--ebh`: 0.5 behind; by
  `visibility: hidden`). It was 0.6 in front, by `display: none`: walking into a portal the eye gets that close for a
  frame or two before the teleport, so the window vanished (a flash of the wall behind it), and coming back from
  `display: none` restarted the opening animations (the opening replayed, without the ripple).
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
  for a split second" after a crossing, for a frame, longer on a slow machine (until 2026-12-16). The tools never saw
  it: their walks went straight from wall to wall. Now, while the eye is within `EYEB` (3) behind a portal's plane and
  over its hole (the ellipse's box, 10 wider), it's drawn `EYEP` (1.6) in front of the surface: past the window's plane
  (0.6) by its perspective's floor (1), as the eye always is going in (`PNEAR`). That's a step forward of at most 4.6
  for a pass, then it walks on; the engine's eye (the aim ray, the crossing) is unchanged, and `EYEC` is the same guard
  for a ceiling. smoke's `exit` drops the player through two floor portals and checks the drawn eye per frame (main's
  build drew it 1.1 under the floor on the crossing frame, every run) and a pose 2 under B. Walking costs the same
  (1.02×, an A-vs-A copy 1.02×, interleaved, unleased). How it was found: `experiments/flicker.js` (crossings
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
  comes to rest half in each, then sleeps. Before (until 2026-12-05) it fell with full gravity to the plane and crossed
  2.5 early, so each crossing cost it 5 units of height, and once the bounce was smaller than that it hopped between
  the two portals every few frames, flipping 180° each time, and never slept. (A box resting at the plane stores a
  velocity of −g·h: the step's prediction adds full gravity, the correction at LF takes the part through back out.)
  The player too (flag `pgf0`, L0), by its centre, though it crosses when its eye does, EYE above: into a floor portal
  its centre is 50 through by then. With this room's gravity all the way there, it came out of the other floor portal
  50 above it at the speed it had 50 below this one: 2·EYE of height for nothing every pass, and between two floor
  portals it rose until it hit the ceiling (until 2026-12-06). Its fraction runs down to `PDEEP` (the crossing's band),
  it gets only the change along P's normal (out of a floor portal into a wall one the other room's down lies along the
  hole: the player sank sideways and stalled short of the crossing), and the damping only where gravity along the
  normal reverses (two portals facing up), so a walk through a pair of wall portals, or a floor and a wall one, keeps
  its speed. Through two portals facing up the player now crosses only with the speed for 50 more units against the
  reversed gravity (≥ 400 units/s at the plane: a jump in, ~640, did while there was one; walking in, ~265, doesn't), and it settles half in
  each like a box (`tools/bob.js out/cascade.html 0 0 0`; from 200 up, `200 0 0`: each pass peaks lower).
- **The rim.** The surface around a portal's hole is solid, and so is the hole's edge (until 2026-12-05 a body whose
  centre was over the hole passed through the surface whole). While a body's centre is inside a portal's ellipse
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
  `PMIN`/`PMAX` and the offset ease back by `exp(−t / REORIENT)` (0.18 s, per physics step; below a threshold they snap
  to rest): the look direction stays while the view rolls upright, as in Portal (Christian Le's LAMP portals: the roll
  "gradually moved back toward zero after teleportation"; Froyok's UE4 portals carry the full rotation and leave the
  re-orienting open). Until 2026-12-05 the crossing went by the centre and only the yaw turned (wall to wall by the
  walls' difference; out of a wall after a floor or ceiling portal facing out of it): a jump of the eye by up to 50
  and of the view's angles. The aim ray and the windows' corner casts unroll the screen point first, the held body's
  screen position is rolled. `tools/turn.js` (floor, wall, ceil) screencasts a crossing and prints the biggest change
  between two frames: on main's build 21–45 at the crossing, now none above walking's (~10). Walking costs the same
  (0.98×, 16 interleaved rounds, unleased). Getting close to a floor portal before crossing, the window's K steps up
  and a frame can show its tiles still blurred.
- **The tractor through a portal.** A held body uses the portals like any body (holes and teleports; until
  2026-11-29 a held body skipped both, so it hit the wall around a portal). `GT` keeps the portal it is seen through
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
  Until 2026-12-05 the second ray started at Q's plane, only when P came before every body: a body resting halfway
  through couldn't be picked through the portal (the ray started inside it) nor by its ghost. `tools/carry.js`: carry through, reach through, back off, launch through. Cost:
  none measurable (walking, nine bodies moving, holding: within the noise of an A-vs-A copy).
- **Globals** `GI GT WP YP PA* PB*` are registers written from LF (`NGI`, …); the clock, the inputs seen (`QS`), the latches, `AP` and `YT` from `#LT`. `--rst` resets them to `#INI`'s start state. Gravity is fixed; css-physics's shake, gravity switch, touch input and Firefox/WebKit fallbacks are gone.

- **Read-back readers**: as css-physics's (its ARCHITECTURE §1), `#LS`'s read-backs are spread over nested readers
  (`#LR1 > #LS`, `cssgraph.readback`, ~70 each: 2 for the lab's 165), each with its start value; the non-inherited
  copies (`SWl`, `SXl`, `THl`) stay on `#LS`, and so does the touch screen's `@media` list.

## 4. Rendering

- `.view` animates the eye (`X0 Y0 Z0`), the yaw (`YT`, `YP`), the portals, the weapon and `GI` from the registers' timelines.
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
  `--wrx/y/z` were first left unregistered: inherited, changing every frame, they restyled the whole copy in a visible
  window every frame; registered non-inherited, a walking pass restyles ~250 elements instead of ~400.)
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
    filed under every element. The first version (a rule per cell on the faces, `.cam>.room>:is(<hidden faces>)`)
    was tried, lists and all, on every element restyled, and walking got ~1.5× dearer; with `.pq:is(…)` it was still
    tried on every face restyled, every pass (92 of 123 ms of selector matching in a second of walking, DevTools'
    selector stats: the trace's `SelectorStats`). Flags on the parent and a one-condition rule per face cost little.
  - Not drawn by Chrome: at some poses in rooms a block face isn't drawn at all (laid out, on screen, plain red, still
    missing), culled or not, and the faces behind it show through. Not reduced to a minimal page yet (alone, or with a
    floor and ceiling, it draws).
- **Portal windows.** A portal is a plane (`matrix3d` of its frame, 0.6 off its surface) with a rim and a window:
  `overflow: hidden`, an ellipse, holding the room again (`.vc`). The window's `perspective` is the eye's distance to
  its plane and its `perspective-origin` the eye's foot point on it, and `.vc` maps the world by the inverse of the
  teleport (B's frame onto (−t, b, −n) of A's). That off-axis projection onto the window's plane is exactly what the
  eye sees through the hole: checked against a render from the mapped eye (`experiments/portal.py`, the same pixels).
  In the copy, the wall of the portal it looks out of (it would cover the window) and that portal are hidden, and so
  is the near portal itself while it lies behind the far one's plane (`--pbh` on the copy, `.p<P>>.win>.vc>.p<P>`:
  portals on the two sides of a wall; it came out in front of its own window, and its window within, drawn whole at
  K 1, covered the view with a coarse copy, or, on a GPU, a flat fill; until 2026-12-16);
  portals have windows again, level after level (`REC` = 3: two windows within the eye's; a copy's eye is the eye
  mapped through the outer portal, `--vex…`, and its windows are drawn whole at K 1, so only the eye's windows compute
  the corner casts), and at the last level they are flat discs (`.pd`). The copies from the `LOD`-th on (default 2: every
  copy within a copy) are lighter, `.lo`: no body shadows, and the spheres' discs face
  a fixed point `LOD_D` behind the portal the copy looks out of rather than the eye, so they don't restyle while the eye
  moves. Walking with the portals in view, per style pass (16 interleaved rounds, unleased, thread time): three levels
  with the light copies 0.84× three without them, the same as two without (0.85×); the window casts alone 0.97×.
  Earlier, against one level: two ~1.24×, three ~1.43× (`REC=1`/`2`, `LOD=99` build the others). Through a portal you see yourself: body 0 draws as a rover in the
  copies (and its ghosts) and is hidden from its own eye. `src/rover.py`: a six-wheeled rover of 38 flat faces (boxes,
  SVG discs and cutouts; treads, eyes, RTG and antenna are painted on, since each face is a layer in every copy it's
  drawn in: docs/PORTAL_COST.md), its turret turned to the view's yaw and its head and gun to the pitch; the chassis eases
  after the player's own turn (`YT`: a 0.45 s transition of its cos and sin, so the wrap never spins it the long way)
  and takes a portal's turn (`YP`) at once; the wheels (mecanum corners, omni middles) spin on the compositor, each
  paused, forwards or reversed by a flag from the velocity in the chassis's frame and the turn it still has to make
  (strafing spins FL and RR against FR and RL, as a mecanum drive does). The rover animates those registers from their
  timelines itself (no inherit chain from `.view`); in the lighter copies only the yaw, wheels still. `ROVER=0` builds the old
  drone (a disc with a visor).
- **What restyles per frame.** Everything that follows the eye is a non-inherited property pulled with an explicit
  `inherit` only where used (`.cam`, the windows, the spheres' discs): as inherited properties on `.view` they
  restyled every element of the three copies every pass. The spheres' discs, which turn to the eye, have their own
  wrappers (`.discs > .dw`), so a box's wrapper and faces never restyle when only the eye moved. (The wrapper passes
  the eye on with an explicit `inherit`, so it restyles with its disc; folding the two into one element measured no
  faster, and the wrapper now holds the disc's ghosts.) `.view` zeroes the keyboard and pointer inputs for its subtree.
  The same holds for the engine: nothing that changes every frame may be inherited into it. The clock read back on
  `#LS` for the player's touch wake (`--TPl`) was an inherited property, and with everything asleep it restyled every
  level, all 90 register cells and the view on every frame (idle 5 ms per pass instead of 2.5). What only a touch
  screen uses is computed only there, in `@media (pointer: coarse)` blocks: `#LT`'s touch registers and declarations
  (18 of its 30 registers), `#LS`'s read-back of the touch wake, `.view`'s read-back of the touch debug bar's registers
  (the clock among them). On a touch screen the pads', buttons' and follower's readings (`--pa`… `--fo`) are animated
  on `#LT` itself and not inherited (from `.ptr` the follower, which flips every frame, restyled everything below
  `#LS` with no finger down), `#LT`'s touch flags are not inherited (`--foc` flips from pass to pass), and the touch
  wake is worked out on `#LT` and passed up in a register (`TH`), so `#LS` doesn't re-read the clock every frame.
  Touch idle went from 40–47 to ~10 ms of style per frame (`experiments/touchidle.js`, alternating with main's page,
  unleased, load ~8). A register that isn't registered (as `TH` once wasn't) is inherited too, its value the
  substituted text: register every register. `experiments/regwake.js` (`IDLE=1`, `TOUCH=1`) lists the register cells
  that restyle and `experiments/ltwake.js` the properties of `#LS`…`#LW` that change from frame to frame (sampled once
  a frame: it misses a value that flips between a frame's two passes).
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
  up to `KMAX` (256); a cut window is small, so up close `K` reaches tens. `K` is a power of 2 (the nearest, in log
  space): each step re-rasters everything in the window, and whole steps of a `K` ∝ 1/distance came every frame or two
  up close, so the copy's walls never finished rastering on a GPU (missing tiles show the window's background, now
  wall grey, not black: walls "going black for a second"). Walking into a portal `K` now steps 1, 2, 4, 8. `experiments/cropcheck.js` checks a cut
  window against the whole one at the same `K` (identical pixels), `experiments/kjump.js` the steps of `K`. The spheres' discs are laid out `DSS` (3) times their size for the same reason
  (a layer under perspective is rastered from the scale at its corner, rounded): `build.py`.
- **Textures** (CC0, `../css-physics/textures/SOURCES.md`; the files are its `derived/`, inlined by `build.py` as
  `__TEX_<name>__`): tread plate floor (luminosity-blended, so the floor keeps its hue), concrete walls and ceiling
  (multiply), and one material per box overlaid on its lit colour (`ui.css` "each box a material"). Plain CSS
  backgrounds, no SVG filters: in software compositing they cost nothing measurable; on SwiftShader the wall textures
  are expensive (§5).
- **The rim** is one layer per portal: an SVG (per colour, `build.py`) of a glow, arcs, sparks and the crisp edge drawn
  on a circle, turned and squashed into the ellipse by `scaleY` after the turn, flickering: compositor animations of
  `transform` (the same function list at both ends, only the angle differing, so it interpolates function by function)
  and `opacity`. Until 2026-12-05 the turn and the flicker were custom properties animated on the main thread (`--ra`,
  `--fo`): the eye's two rims restyling every frame cost a fifth of a walking style pass (0.80× with the rims still,
  interleaved, unleased, load ~10-15), and the turn stuttered at the engine's frame rate. That `--fo` also shared its
  name with the touch follower's reading, whose registration (inherited, initial 0) came later and won: a still rim
  (the med and low presets) drew at opacity 0. What made it cheap enough to draw (each step measured): `will-change: transform` (otherwise the turning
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
- **A body partway through a portal** (ghosts). The part behind P's plane is hidden behind P's window, so the part that
  comes out of Q is drawn by a ghost: each body's wrapper (and a sphere's disc wrapper) holds `.gg > .gh.gP > .gm >`
  the body's faces again, `.gm` mapping it by the teleport map P → Q relative to the wrapper (`matrix3d`: the map's
  linear part, and the shift that takes the body's centre to its image). The ghost's part that maps behind Q's wall is
  hidden by the wall and Q's window (which shows it from the other side); what sticks out of Q is the part behind P.
  The eye's view has both ghosts per body, the copy in P's window (the view out of Q) P's, so looking into P the body
  goes on through it. A ghost shows while the wrapper's flag `--gsP` is on: the body straddles P (its centre inside P's
  ellipse, within its bounding radius of P's plane). Until 2026-12-05 it was a looser test, the centre within PH + the
  radius of P's centre (near but not straddling, the ghost lies wholly behind Q's wall), but with the portals side by
  side (a shot pushed aside by the other) a body straddling Q was near P too, and its part through Q's hole, behind
  P's plane as well, was drawn coming out beside Q: a third copy sunk in bare floor. The exact test costs nothing
  measurable walking (0.93×, A-vs-A 1.03, interleaved, unleased). A sphere's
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
  discs): each ball (not the player) has one of css-physics's materials style's four textures (leather, felt, marble,
  oak, tinted by its colour; a level's `--material`, else in turn: the lab's are marble and oak), and the texture
  rolls with it. Its disc clips the ball's cube, drawn as the cube's three faces towards the eye, each a 2D `matrix()`
  on the disc: the cube projected orthographically along the line to the eye, M = G R (G the world in the disc's
  frame, from the unit vector to the eye; R from the quaternion, which the disc wrapper now animates too). Of each
  axis's two faces at most one faces the eye, so one element per axis takes the side towards it (it swaps edge-on,
  where it has no area), and faces towards the eye never overlap: no sorting. Each face is a layer (`will-change:
  transform`), rastered once; the compositor moves it. Over them `::after` draws the shading, the platforms' shade
  (`--ls`) and the held tint (no rings, held or not). The light copies (`.lo`) and the low and min presets
  draw the plain disc, and low and min compute none of the cube (gen.py "Quality low and min: plain balls"): the disc's
  matrix is `initial` there (its declarations lose the cascade, so they're never evaluated) and the wrapper reads no
  quaternion (4 read-backs instead of 8 under min); `tools/quality.js` checks it. Under min, walking, the discs went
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
  values, `--iSH<i>`, are computed by the build). Until 2026-12-06 each wrapper computed the product itself, in every
  scene copy, and a sphere's disc wrapper at every move of the eye: ~0.14 ms per floating platform per walking pass. `.bx` mixes it into each face's colour; a sphere's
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
  `#q…:checked ~ #app …` on just the elements it changes. med: two levels of portal views, a still rim. low: one level,
  a quarter of the windows' pixel budget (`--qwa` in `K`: as `WMAX` 2), a still rim, no ripple, body shadows or
  textures (the platforms' shade on the bodies stays: it costs the render nothing). min: no portal views (flat discs), no rim, no baked lighting,
  and the bodies unshaded with none of the shade's work left (gen.py "Quality min: …"): each `NSH<i>` is taken out of its
  body's awake rule on `#L0` into a rule `#qmin:not(:checked) ~ #app #L0` of its own, the readers' lists drop the `SH<i>`
  read-backs (57 on `#LS` instead of 63 in the lab), the register cells holding only `SH` registers are `display: none`,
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
  - (tried and dropped, 2026-12-06: the gun's lamp going dark and a ✕ over it on a shot that wouldn't land (`AL`
    0). Reading `AL` (the sound's register, gone with it), a per-pass value of `.view`, anywhere in `.hud` (an explicit
    inherit or a style query) made every walking pass restyle the boxes' faces and the windows' walls, ~1.6x the
    restyles; a leaf directly in `.view` read it for free.)
- **Click to play** (`.fz`, ui.css). The keys reach the game only while `#app` has the focus, and Chrome's `:focus`
  also needs the window to be focused and active (Blink `SelectorChecker::MatchesFocusPseudoClass`:
  `FrameIsFocusedAndActive`), so switching windows shows the layer and switching back hides it. Without it (after a click outside the page or a switch to
  another window) a layer over the game says so. A press on it focuses `#app` (a button takes the focus on a press)
  and is the pointer's, like the quality picker's (`--mp`, `--mph`; no `--kbw`, `--kbh`), so its click, which toggles
  `#jp` like Enter, is no gun change, and the press is no shot (it's outside the grid). It
  stays up while pressed, and 0.4 s after the focus comes back (`visibility` by a delayed transition): coming back
  from another window by a click, the window's focus returns before the press is hit-tested, so without the delay
  the press went through to the grid and fired. `tools/focus.js` checks both ways back. On touch
  it never shows (no keys).
- **Portal light** (`gen.py` "Portal light"). Each portal tints the face it is on: a `::before` over every room face
  and platform top holds two radial gradients (A's, B's), placed from the portal's centre (`--cAx`…, inherited, so they
  change only on a shot) in the face's own box, as strong as the portal is on that face (its surface code and, on a
  platform's top, its platform). It's above the lightmap. Static paint: the faces repaint when a portal moves, and
  `tools/restyled.js` shows none of them restyling while walking.
- **No sound.** From 2026-11-29 to 2026-12-16 every grid click loaded a sandboxed page whose `<audio><source media>`
  played a sound picked by its iframe's width; removed as not worth its cost (the rift landing test on every pass, a
  register, a frame, a history entry per click). How it worked and how to bring it back: `docs/SOUND.md`.

## 5. Cost

Rendering, 2026-12-07 (interleaved, unleased; load 9–14 with another session's 2-day-old renderer at 2.5 cores):
`walkab.js`, units walked in 1 s (real time is 380), rooms / lab: before 40–42 / 96; tiles 45–52 / 125; tiles and
window culling 67 / 206. By preset (rooms, tiles, before culling): high 68, med 91, low 122, min 200. A walking pass
is still ~60% drawing-side restyles (bodies and the visible window's copies, each moving body restyled in every copy)
and ~40% engine; the compositor draws ~4 ms of cc work per frame for rooms' 168 faces in up to 7 copies (1.6 with the
block faces hidden).

Headless Chromium 153 (`node tools/cost.js out/cascade.html`), 2026-11-28, on a loaded machine (load average 3–6;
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

Optimization pass (2026-12-05; §4 "What restyles per frame", the rim): `tools/cost.js` alternating with
main's page (9f5bfd1), 3 rounds, unleased, load ~8 with another session's smoke test beside it, so read as rough: style
per frame idle 9.9–13.8 → 5.4–6.8 ms, walking 39.5–55.7 → 28.4–43.2 ms, strafing 48.6–57.2 → 43.0–47.4 ms; walking per
style pass 0.81× (`tools/walkcost.js` through `ab.js`, 10 rounds, IQR 0.65–0.91, before the portal-hole gating); touch
idle (`experiments/touchidle.js`) 40–47 → ~10 ms per frame, 19–21 → 45–46 fps. What it was: the clock read back as an
inherited property (the whole engine every frame at idle), the touch inputs and flags inherited (the same on touch
screens), the touch work computed on desktops, the rims' main-thread turn (a fifth of a walking pass), every body's
portal-hole tests on every pass while both portals were placed (`--ho…`, now only for awake bodies), an unanchored
`:has()` on `#snd`. Not the registered-property count: an element's restyle costs the same with 0 or 12,000 unused
registrations (`experiments/regcount.py`). Walking with a rift gun costs the same as with the tractor (1.01×).

Platform slots (2026-12-06; §3 "Platforms", the shade register, the rift ray and fit): style per pass against main's
page (d3a1e6a), the same geometry on both (`XPLATS`, `XBLOCKS` in gen.py), `ab.js`, 8 rounds, interleaved, unleased,
load 8–13. Today's 4 platforms: walking 1.01× (IQR 0.87–1.06), all bodies moving 0.99× (0.94–1.00), the rift gun 0.99×,
idle the same. 16 platforms (12 floating pillars), relative to main at 4: walking 1.01× (main 1.33×), all moving 1.07×
(main 1.40×), the rift gun 1.04× (main 1.33×). 16 with 12 small floor blocks: walking 0.96× (main 1.06×), the rift gun
1.09× (main 1.09×: the ray and the fit, ~0.7% per block, only with a rift gun selected). Per platform now: walking ~0,
all moving ~0.5%, a floating one ~0.3% with the rift gun. The page grows ~28 KB per platform (the slot rules).

Runtime blocks (2026-12-16; §3 "Runtime blocks", the playtest page): style per pass, `ab.js`, 6 rounds, interleaved,
unleased, against the same level built with its blocks as numbers. `levels/playtest.css` (4 blocks, 8 bodies): walking
1.11× (IQR 1.06–1.13), all bodies moving (`tools/movecost.js`) 1.12× (1.10–1.12), idle the same (`tools/cost.js`:
1.69–1.76 ms per pass on both). The lab built with `RTB=10` against the lab: walking 1.10× (1.07–1.40). The extra is 3
slots per body (the lab's 2) and the 10 slots' terms, each a `var()` where a number was. The page is 2.7 MB (2.1
static); the lab with `RTB=10` is 3.5 MB (10 bodies × 3 slots × 10 blocks of slot rules).

Levels (2026-12-06; `levels/rooms.css`: six rooms, 41 blocks of which 19 are wall pieces, 168 faces drawn, slots
3/4/4/4/4/5/4/4/3/3 per body), against the lab, `ab.js`, interleaved, unleased, load 12–17 with other sessions' browser
benchmarks and a 26-hour renderer of another session using 16 GB (so the spreads are wide and repeat runs moved by
±20%): style per pass walking 1.02× (IQR 0.92–1.24), walking with a rift gun 1.15–1.21×, all bodies moving
1.44–1.51× (IQR 1.27–1.64), idle 1.06× (0.95–2.04). With bodies moving, the extra is `#LW` (the near tests: every
block per slot per awake body, 3 `var()`s each) and `#L0` (a rule per block per slot per body): 19–24% and 19–22% of a
pass. Slot names took `#L0` to 12% (`#LW` + `#L0`: 41–43% → 37–41%, three interleaved traces); a grid made `#LW` dearer
(§3, "Not a grid"). Frame rate idle (`tools/cost.js`, one run each): 23 fps against the lab's 43 at the same style
cost per pass: drawing 168 faces in up to 7 copies of the room (the eye's and the portals' windows) in software
compositing, where the compositor was already saturated in both (`experiments/profile.js`: DrawAndSwap ~0.9 s of 1 s).
Not measured on a GPU. What's left per block: walking ~0, a rift gun ~0.5%, all bodies moving ~1.2%.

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

**Slow devices** (2026-12-16; `experiments/lowend.js`: fps, physics speed, where each second goes, and `pergame`, the
renderer main thread's CPU time per second of game time, which is what a device needs to keep real time: thread time,
so load inflates it less than wall time). Interleaved, unleased, load 6-19 from other sessions' browser jobs.
- The main thread is the limit on every path tried. Under min, walking in the lab, style is 70-90% of it (~6.8 ms a
  pass when quiet), about 60-65% engine (`#LT` 0.63, `#LS`'s read-backs 0.64, the register cells 0.94, `#L0` 0.52, the
  levels) and 35% drawing; layout, pre-paint and commit are ~5 ms a frame. With CDP CPU throttling ×4 (a slow
  phone's main thread): 16 fps, physics at 0.37× real time. Physics speed is the style passes a second ÷ RATE, so
  only a cheaper pass or fewer passes per game second help. In the lab with no portal open, min costs what high does
  (no windows to drop): its 0.55× is against high with portals.
- **RATE 60** (`make lite`: `out/lite.html`, the lab at RATE 60 with min checked): pergame 0.75× (6 rounds, IQR
  0.64-0.87; A-vs-A 0.96), so a slow device runs ~1.33× faster in game time at the same fps, and a 60 Hz one runs a
  step a frame instead of 1.5. It needed only the sleep test scaled with the step (gen.py `SLEEP_K`, `SLEEP_DX`,
  `SLEEP_DA`: the same 0.5 s and speeds at any RATE, unchanged at 90) and the tools told the page's rate (BODYINFO
  `RATE`, `SLEEP_K`; `tools/lib.js` `rateOf`, `sleepK`). Passing at RATE 60 in Chromium: smoke 19/19, plats 16/16,
  carry 4/4, ghost 1/1, quality 10/10; in Firefox smoke 18/19 (transit, which also failed 1 of 3 at RATE 90 there, at
  24% of real time under load: open). Firefox runs one step a frame, so RATE 60 is real time there at 60 fps.
  **RATE 45** sinks the stack (box 2 from y -61 to -27 into box 1 over 6 s; css-physics found the same,
  `../../css-physics/docs/HISTORY.md`): it needs a solver that holds stacks at big steps (the soft step).
  Not yet run at RATE 60: rooms and the playtest page (more bodies: css-physics's 32 at RATE 60 left 5 awake), touch.
- **Render scale** (`experiments/rs50.css`, a dead end on this machine): the scene drawn into a half-size surface
  and scaled up. A surface is drawn at its layout size only if its path to the screen has perspective that survives
  flattening (cc `UpdateSurfaceContentsScale`): `.view`'s `perspective` on a flat child's 2D scale doesn't (flattening
  drops the z terms); a 0.01° `rotateY` does. The scene's quads then cost ~1 ms instead of 16.6 per frame in software
  compositing (`experiments/drawsplit.js`: `SoftwareRenderer::DoDrawQuad`), but the stretch is now a perspective quad
  over the screen, ~9.5 ms on Skia's perspective path: 18.1 → 11.8 ms a frame at 1/4, no gain at 1/2. With GPU
  compositing (`GPU=1`) the compositor took ~1 ms a frame and the main thread was saturated, so it changed nothing.
  It could still help a fill-limited GPU at a high device pixel ratio: not measured on one.

## 6. Limits

- Chrome, and Firefox 162+ (§7). Safari isn't attempted (no `if()` before 27.x, `scroll-initial-target`).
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
- Touch (§2 "Touch"): the finger-down signal (the follower) is one bit for every finger: a thumb lifted while another
  stays down keeps its pad held until both lift. Taps (fire where tapped, the tool bar) work only with no other
  finger down; the buttons work any time. A vertical push that passes the scroll slop within frames that all measure
  x (the pads measure x and y in turn) loses its y: the scroll gesture cancels the slider before a y frame sees it, and
  the pad stays held at y 0.5, no walk (seen in `tools/touch.js` on a slow page, pushed 0.9 of the pad in 24 moves; a
  fast flick on a phone could do the same). Not fixed.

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
| The arrows scroll up to 205 px in a frame (30 Hz repeats, 20-40 fps), past half the walk's 400 px period: the latch read the other way and the walk turned round | a `--wk` period spans 1600 scroll px (`WKP_FF`; `--wk` still 0-400, so the latch is unchanged) |
| Space doesn't make a button `:active` ([68851](https://bugzilla.mozilla.org/show_bug.cgi?id=68851)) | left: CSS can't tell Space's release, which clicks `#app`, from Enter, so Space is the next gun too |
| Scroll-driven animations update stale timelines only at the next frame ([2048416](https://bugzilla.mozilla.org/show_bug.cgi?id=2048416)) | left, as in css-physics: one physics step a frame (60 a second at 60 fps against 90: two-thirds speed at best) |
| 3D planes that intersect are drawn in document order | left (a platform's near face can draw over another's) |
| The level editor (`editor/gen.py`): 591 `if()`s, 381 of them keyword picks in hand-written rules (a digit shown, a knob, a stepper's buttons, a piece hidden while it's out) | ffcompat with the editor's kinds: every flag is the parent's (the stage that computes it is an ancestor, and its value inherits), except in `FF_OWN`'s rules, whose flag is computed on the element itself by its slot class (`.ph.s4` reads `--on`, which `.s4` computes from the latch `--Db4on`): one rule per slot, `sel:where(.s4)` (`:where()` keeps the specificity), asked of the parent, which carries the latch. Firefox has no range style queries (`@container style(--v < 0)` never matches): a range in a parent-kind condition is a 0/1 helper `--ffr<n>`, registered in the Firefox block (an `@property` there: Chrome drops it) and computed on the selector's first compound (`.n` of `.n .m`). editor.js's first check (Chrome, CSSOM) fails a keyword `if()` that reads a flag a rule computes on its own element, unless `FF_OWN` lists the rule. The blocks are +141 KB (724 KB in all): Chrome's load 1.07-1.09x (A vs A 1.02; the same bytes as a comment: 1.06x, so it's tokenizing), nothing per drag. A Firefox-only `<link media="(-moz-device-pixel-ratio)">` wouldn't block Chrome's render, but it relies on a deprecated feature, and every fallback would come after rules that override it now (the touch layout's `.kn{display:none}`) |

The harness: `BROWSER=firefox` on any tool built on `tools/lib.js` that needs no CDP (smoke, plats, carry, ghost,
apart, quality, focus, keys, wincull, wallportal, facecull, innerwalls, show); not the tracing, screencasting or
touch ones; and editor.js and playtest.js (both pages in Firefox: `lib.js` `setClip` writes the clipboard from a click, which
is the only way Firefox lets a page write it, and `copied` reads a copy as the selection, because a clipboard read shows a paste menu there). `FIREFOX=/path` picks the build, else the newest in `~/pw166/browsers` (Playwright 1.66's Firefox 162,
installed beside the image's 157: `PLAYWRIGHT_BROWSERS_PATH=~/pw166/browsers PLAYWRIGHT_SKIP_BROWSER_GC=1 npx
playwright@1.66.0 install firefox`), driven by css-physics's Playwright 1.64. Physics time counts one step a frame
there (`lib.js` `STEPS`).

