# { Cascade } (css-fps)

A first-person physics sandbox in pure CSS: walk and strafe (arrows) among platforms (no jump: their tops are reached
through portals), a tractor gun that picks up and launches bodies, a rift gun that opens two portals bodies and the
player pass through. `src/gen.py` generates the engine (a fork of css-physics's `gen3d.py`); `src/build.py` builds the
page. Read `docs/ARCHITECTURE.md` first.

## Hard rules
- The page contains **no JavaScript**. JS is fine in `tools/` and `experiments/` (harnesses only).
- Chrome first, and Firefox 162+ must keep working, **at no cost to Chrome**: what Firefox needs goes in blocks Chrome
  drops (`@supports not (top:if(else:0))`, `@supports not (scroll-initial-target: nearest)`),
  never in rules Chrome applies. `src/ffcompat.py` (build.py runs it) writes a fallback after every rule with an `if()`
  and fails the build on one it can't make: a new keyword `if()` (a `display`, an animation name) needs its flag in one
  of its kinds (its docstring). ARCHITECTURE §7. After changing the page, also run smoke in Firefox (below).
- The solver is css-physics's `../css-physics/src/rigid3d.py` (broadphase, narrowphase, solve, final state, lowering,
  emit/render helpers; `rigid3d.css` for shared page CSS; the stages in `src/solver/`, written on
  `../shared/py/cssgraph/`, as gen.py's own values are): `gen.py` builds the model and calls
  it, with hooks for what the game needs (the broadphase's `plane_mask` for portal holes and platform faces out of
  reach, its `planes` and `M.DYN` for the platforms' groups, planes chosen per step; the ray cast's `skip`).
  A change there reaches css-physics too: run its smoke test as well (`../css-physics/CLAUDE.md`).
- Test in headless Chromium yourself; report the smoke test's lines (and Firefox's, below).

## Commands (in css-fps/)
- `make page`: `out/cascade.html` (PLAIN: carries the `<!--BODYINFO-->` the tools read; ~2 s; written to a temp file and
  renamed, so a server never sends half a page; a build stamp, commit + time, shows top right). `make dist`: the same
  without it, in `dist/index.html`, plus the playtest page `dist/playtest.html` (`/playtest`) and the editor, `dist/editor.html`
  (`/editor`). Both build the lab, `levels/lab.css`.
- `make playtest`: `out/playtest.html`, the playtest page: `RTB=10` (gen.py), 10 block slots read from `#INI` (`--iB<k>…`, which
  the editor's Level CSS writes), so a pasted level's blocks apply too (ARCHITECTURE §3 "Runtime blocks"; ~1.1x the
  style cost; start level `levels/playtest.css`). `node tools/playtest.js` (~1 min): the editor's copy pasted there (a new
  block drawn, a cube on it, a moved block, a slot switched off, a removed body that stays out, a portal on a pasted wall hiding what's behind it in the other window), pass/fail. A body the
  editor removed (`--iO<i>on: 0`) is parked, frozen (`read_back(off=…)`) and hidden (ARCHITECTURE §3). `LEVEL=x.css RTB=10` builds any level
  that way: the lab built so passes smoke and plats.js (both need the lab's seven bodies; playtest.css has eight). The lab
  and other levels' engines are unchanged by RTB code: compare gen.py's output with main's after touching it.
- Levels are CSS files in `levels/` (format and costs: `levels/README.md`): `make out/<name>.html` builds
  `levels/<name>.css` (`make out/rooms.html`: the six-room test level). `LEVEL=levels/x.css` picks the level for
  `src/build.py` / `src/gen.py` directly. `node experiments/levelview.js out/rooms.html x,z,yaw ...` screenshots
  viewpoints into `out/levelview/`.
- `make editor`: `out/editor.html`, the level editor (`editor/gen.py`; no JavaScript either: drags are `:active` + `:hover` read by
  `:has()` into a few integer inputs, the rest is a cssgraph program, values are latched by 999999 s transitions, the
  Level CSS panel is copyable text: the level file, then its `#INI` for the playtest page's level CSS box). Its two latch rules
  and why it's fast are in gen.py's docstring: keep them when changing it. Firefox: ffcompat writes its fallbacks too
  (gen.py `FF_OWN`: the rules whose `if()` reads a flag computed on the element itself, rewritten per slot onto the latch its
  parent carries; ARCHITECTURE §7); editor.js's first check (Chrome) fails a new such rule that isn't in `FF_OWN`.
  `node tools/editor.js` (~2 min; ~45 s in Firefox): real drags,
  the view's turns, pass/fail, and the copied Level CSS built as a level, its `#INI` checked against the one gen.py writes.
  On touch (`@media (pointer: coarse)`) it's tap, then tap (a finger can't drag): `node tools/editor-touch.js` (~40 s), real
  taps on a phone upright and sideways, the layout, pass/fail. Small screens: the room fits its pane, the phone layouts
  are media queries at the end of gen.py's CSS. Drag cost: `node ../shared/js/ab.js -p movems 'node tools/editorcost.js {}' a.html b.html`.
- `make smoke` (~90 s): `tools/smoke.js`, pass/fail: settle, the page arriving in parts (no gun change at load), arrow walk (no pause) and ← → strafing, Space (does
  nothing: no rise, walk or gun change; Enter the next gun), the gun wheel and Enter (and no gun change from Space
  or a click), the step's side (no climbing it), look, tractor pick and launch, a portal shot, a box
  thrown through a portal, a portal under the sleeping stack, the player through a floor portal, a portal on the
  step's top (and a blocked shot that doesn't replay the opening; then onto the step's top from a ceiling portal), floor to ceiling portal (the eye, no window from
  behind), portals that slide to fit (no sinking into the floor, clear of the platforms), wall portals snapped down to the floor
  or the ledge (`PSNAP`; walked through, floor to ledge), a walk through a wall portal (no
  opening replayed, no window hidden, the eye never within 1.6 of the plane: the flash), a drop through two floor portals (the eye never drawn just behind the far one's plane: ARCHITECTURE §3 "The eye just out of a portal"), reset. The walking distances scale with the measured frame rate
  (physics runs at most two steps a frame). Skipped while nothing changed;
  `RERUN=1` forces it. Real time: run nothing else beside it. One check, or a flake hunt: `node tools/smoke.js out/cascade.html step,platform 6`
  (the named checks, 6 times each); a harness error fails its check and the rest still run. One browser for the run,
  a new page per check, used once the room is at rest (`ready`); waits for physics in physics time (`waitPhys`, `until`).
  Every check prints `PASS name: …`/`FAIL name: …` and a last line `PASS n/n` or `FAIL k of n: …` (`../shared/js/verdict.js`).
- Firefox: `BROWSER=firefox node tools/smoke.js out/cascade.html` (~10 min: Firefox runs one physics step a frame and,
  headless here, 20-40 fps; not make-skipped), and any other `tools/lib.js` tool that needs no CDP (not the tracing,
  screencasting or touch ones). `FIREFOX=/path`, else the newest in `~/pw166/browsers` (Playwright 1.66's Firefox 162,
  beside the image's 157, which is too old: ARCHITECTURE §7 has the install line). In Firefox Space is the next gun
  too (no `:active` on Space: bugzilla 68851): smoke expects it there (`SPACE`). Passing there (2026-12-16): smoke
  19/19, quality, wallportal, carry, plats, ghost, apart, focus, wincull, facecull, innerwalls, `show.js` (the song
  loads at page load there, paused until the click: bugzilla 2030271), and the editor and playtest page: `editor.js`,
  `playtest.js` (both pages in Firefox), and `focus.js`, `quality.js` on `out/playtest.html`. Not `editor-touch.js`
  (CDP touch: Firefox's touch path is untested). The tools paste with `lib.js` `setClip` (Firefox gives the clipboard to a
  click only) and read a copy with `copied` (Firefox: the selection).
- The presentation page (`out/show.html`, `SHOW=1`, `src/show.py`, its settings `timeline.json` via `src/timeline.py`,
  its level `levels/show.css`): `make show` (~3 s), `make show-watch` (rebuilds on save). `make show-check` (~60 s,
  real time, make-skipped): `tools/show.js`, pass/fail from the start page (no stray text, a drag, the tray's walls)
  through each step at its timeline time to the controls, a walk and the platforms risen. Run it after changing
  `show.py`, gen.py's `SHOW` parts, the page's classes or variables show.py styles (the camera, the room, the HUD, the
  gun, the grid), or the solver: the show's CSS names them, and a rename breaks it without an error.
  The show has music (`music/README.md`): the click starts "Miami Nights - Extended Theme" (Kevin MacLeod, CC BY 4.0:
  its credit is on the page until the HUD comes in) through an `<object>` on the audio file that's `display: none` until the button is
  checked (an unrendered object doesn't load; Chrome plays an audio file in a frame as a media document, which
  autoplays on the click's activation). `timeline.json`'s times can be the song's cues (`song.cues`: `"sax+6"`), found
  by `experiments/song/cues.py` (stems, entries, swells, percussive voices, beats; a venv, its README). show-check's
  `song` check: not loaded before the click, playing after it, its offset from the animations printed (`song.lead_in`).
- `make invariants` (`SEEDS=1-8`, `FAMILIES=…`; `make invariants-quick`: seeds 1-2): css-physics's invariant checker
  (`../css-physics/CLAUDE.md`) on the lab, `tools/invariants.js`: seeded scenes stepped one step at a time from the
  page (not real time), the player parked asleep in a corner, platforms as static boxes; failing scenes get a page
  starting from them (`out/inv/seed<k>-<scene>.html`), the run `out/inv/report.html`. Run it after changing the
  solver, the platforms' contacts or anything named like an engine register (the `--q<c>x` clash reset every cube
  upright; it fails `spin`).
- `node tools/touch.js out/cascade.html` (~60 s): the touch controls on a phone viewport, real touch input (two-finger
  walk and look, the buttons, tool bar, portal where tapped, tractor), pass/fail. Run it after
  changing input, the HUD, the pads or the grid.
- `node tools/focus.js out/cascade.html` (~20 s): "click to play", pass/fail: the layer shows when `#app` loses the
  focus, and a click on it (short or long) gives the focus back with no shot or gun change; also a press right as the window gets the focus back.
- `node tools/apart.js out/cascade.html` (~30 s): a portal shot onto the other one lands beside it, PASS/FAIL.
- `node tools/wallportal.js out/rooms.html` (~1 min): portals on a block marked `--portal: 1` (a shot lands, a plain wall
  blocks it, the player and a thrown box go through, a box behind the wall stays and isn't drawn in the other
  window), PASS/FAIL. Run it after changing
  the rift shot, the crossing or the slots' holes. `node experiments/shoot.js page x,z,yaw gun px,py,pz ...` fires
  at world points (y up) and prints where each portal landed.
- `node tools/innerwalls.js` (~3 min, the playtest page; `[page] [names]`): portals on walls inside the room, each case
  building its room through `#INI`'s block slots, pass/fail: one portal on each side of a wall (the windows; walking and
  a box through, both ways), a 10-thick wall, a wall's x side to the room's wall (a turn), two walls face to face (a
  tunnel), the snap to the floor (not under a wall off the floor), a block against a wall's side or on a top (the
  portal kept clear of it), a narrow wall's second portal. Run it after changing the rift shot, the windows or the
  crossing. Views: check them with GPU compositing (`--use-angle=swiftshader --enable-unsafe-swiftshader`); the tools'
  `--disable-gpu` (software compositing) drew portals on both sides of a wall right while a GPU showed flat fills, and
  drops some block faces outright (`bugs/`: the 3D split).
- `node tools/plats.js out/cascade.html` (~1 min): bodies on and against every platform (a box and a sphere dropped on
  each top, a box at an edge, a sphere thrown at a side, a box pushed from a top into a higher neighbour's side),
  PASS/FAIL. gen.py's test geometry, added to the lab: `XPAIR=1` (two blocks 20 apart), `XSTAIR=1` (a stair: four
  slots), `XPLATS=n` (pillars under the ceiling, for cost A/Bs), `XBLOCKS=n` (small floor blocks); build with e.g.
  `XSTAIR=1 PLAIN=1 python3 src/build.py out/stair.html` (its lightmaps are cached beside the page, not in `levels/`).
- `node tools/quality.js out/cascade.html` (~30 s): the quality picker, pass/fail: each preset's label checks its radio,
  keeps the focus on `#app`, doesn't move, fire or change the gun, and draws what the preset says (min: bodies unshaded, no shade computed); Enter and the wheel over
  the picker still work, and Space still does nothing.
- `node tools/turn.js out/cascade.html floor|wall|ceil [runs]`: through a floor, wall or ceiling portal pair, the
  biggest frame-to-frame change (a snap of the view stands out), the roll/pitch/eye offset after the crossing and how
  long they take to ease back (ARCHITECTURE §3, the camera through a portal); `SAVE=1` keeps the frames in `out/turn/`.
- `node tools/flash.js out/cascade.html 12`: walks through a wall portal 12 times, screencasting, and flags one-frame
  flashes (luminance jumps, black). `node experiments/flicker.js out/cascade.html [scenarios] [runs]` screencasts crossings of other kinds (floor, wall,
  at an angle, backwards; header) and `experiments/flicker.py` flags frames unlike their neighbours; `experiments/pose.js`
  holds one camera pose still (the crossing frame, which a screencast usually skips); `experiments/tilemem.js` traces
  Chrome's tile memory and frames drawn with missing tiles through a crossing.
- The frame recorder (`tools/rec/`, harness only): `make rec` serves the repo on http://localhost:8767/ with
  `rec.html`, the game in a frame (any page in `out/`) that captures its own tab (Chrome: "share this tab"; Region
  Capture crops it to the game) and keeps the last few seconds; S saves them to `captures/<time>/`: `f0001.jpg`… (each
  frame the browser drew), `sheet-NN.jpg` (contact sheets, 48 frames each), `frames.json` (times, the state row each
  frame most likely shows, a row or two late), `state.json` (every `#INI` register from `#LS`, the camera, each window's
  K/crop/wof…, per animation frame; keys and clicks). `view.html` steps through a capture and saves marked frames and
  notes (`notes.json`). When the user hands over a capture, read its `notes.json` and marked frames first.
  `node tools/rec/repro.js captures/<name> <frame>` prints that frame's state as a `pose.js` command (`RUN=1` runs it:
  the frame redrawn headless; `GPU=1` as a GPU draws: software compositing has its own 3D-split bug, `bugs/`).
  `GPU=1 node experiments/recplay.js captures/<name>` replays its camera at its timing, view size and scale, and traces
  frames drawn with missing tiles (`FROM=`/`TO=` frames; SwiftShader at 2x runs ~7 fps, so timing doesn't carry over). `xvfb-run -a node tools/rec/test.js` (~40 s; tab capture needs a headful browser): pass/fail end to end.
- `node tools/play.js out/cascade.html`: a scripted session printing the state and saving screenshots in `out/`.
  `tools/throw.js`, `tools/portal.js`: one scenario each, step by step. `node tools/carry.js out/cascade.html` (~1 min):
  the tractor through the portals (carry a box through, reach through to pick one, back off, launch through), PASS/FAIL.
  `node tools/ghost.js out/cascade.html`: a body partway through a portal is drawn coming out of the other (ghosts), PASS/FAIL.
  `node tools/bob.js out/cascade.html [drop] [body] [x]`: a body dropped into a floor portal (another floor portal
  beside it), logged per frame: the bob between them and its rest, the rim (`x` off the middle), throws (`INI=`), the player (`body` 0); its
  header has the cases. Run it after changing the portals' physics (the rim, gravity through a portal, the crossing).
- Speed with bodies moving: `node ../shared/js/ab.js -p movepass 'node tools/movecost.js {}' a.html b.html` (all six
  dropped over and around two floor portals: the rims and the bob at work).
- The balls' materials (ARCHITECTURE §4 "Balls with materials"): `node experiments/ballcost.js page.html` (both balls close
  in front: strafing and rolling, style per pass, raster, draw, fps; `CSS=x.css` a variant; one field per `ab.js`
  run, e.g. `-p rollfps`). A level picks a ball's look with `--material` (`levels/README.md`). In a clipped element
  (overflow, mask, clip-path), 3D faces that cut each other's planes (a cube's faces 1 px oversize) lose pieces with
  software compositing (`bugs/chrome-software-3d-split-under-clip.html`).
- `node tools/cost.js out/cascade.html`: style, layout and paint per frame, idle, walking and turning.
  `node tools/restyled.js out/cascade.html`: which elements restyle per pass while walking.
  `node experiments/elemcost.js out/cascade.html` (`IDLE=1`): ms per pass by element, from the gaps between Blink's
  ResolveStyle trace instants (each fires when its element is done; an element's animation update and a cheap restyle
  without an instant land on the next one, so read it as a guide and confirm with an A/B).
- The player is drawn as a rover (`src/rover.py`, ARCHITECTURE §4 "Through a portal you see yourself"; `ROVER=0`: the
  old drone). Look at it: `python3 experiments/rover_preview.py out/rover.html` (the model alone, six poses, no engine);
  `node experiments/selfview.js out/cascade.html` (through portals in the free corner, 2x; `name:iYT=…,gun=1` views);
  `node experiments/roverturn.js` (frames while turning), `node experiments/roverprobe.js` (heading, wheel flags while
  turning, strafing, walking). Its cost with it in view: `node ../shared/js/ab.js -p roverpass 'node experiments/rovercost.js {}' a.html b.html`;
  `CORNER=1 STRAFE=1 node tools/restyled.js` for what restyles there.
- `GPU=1` (any tool on `tools/lib.js`): GPU compositing and raster on SwiftShader, as Chrome with a GPU draws, instead of
  the profile's software compositing; `GPU_ARGS` adds flags (`--force-gpu-mem-available-mb=64`: a small tile budget).
  The game starts with no portals: a harness that walks through one opens with `L.TWO` (`ROOMS_TWO` on rooms.html).
- `tools/lib.js`: open a page (`open`; `{browser}` from `shared()`: a page in one browser for many, as smoke does;
  `openAt(page, {ix6: -420, isc6: 0, …})`: changed start values, `#INI` names without the dashes, an unknown name throws),
  wait until the room is at rest (`ready`), wait in physics time (`waitPhys(t, s)`; `until(t, fn, s)` polls a
  condition with a physics-time limit: the engine runs at most two 1/90 s steps a frame, so a loaded machine runs it
  slow), read registers from `#LS` (`state`), hold a key like a keyboard (`hold`), log the
  player per frame (`startLog`/`stopLog`), the look now (`look`), the cursor position that aims at a
  world point (`aim`: it turns the view through the zones first if the point is off the middle), turn the view until a
  point is straight ahead (`face`: walking goes the view's way), project a world point through the camera
  (`project`), click, press an element (`press(t, '.gr .q.qr')`: reset; the touch bar's cells are `.qt`), a wheel notch (`wheel`), pick a gun (`gun`: notches, each waiting for the change), close what a failed check left open (`closeAll`).

## Gotchas
- Page classes must not reuse the engine's: `.w<i>` (body wrappers), `.b<i>`, `.s<i>` (shadows), `.d<i>` (discs),
  `.k<k>` (walls). The weapon slots were `.s0`… once and took the shadows' margins.
- Explicit `inherit` reads the parent: wrapping `.cam` in `.look` silently moved the camera to the origin until
  `.look` passed the eye on. And an element whose own values change recalcs all its children if one of them
  inherits explicitly (Blink `ComputeDifference`).
- Anything the eye changes every frame is a non-inherited property with explicit `inherit` where it's used (§4);
  an inherited one restyles all three scene copies. The same in the engine: a register read back for one element's use
  (`#LS`'s `--TPl`…) must be registered `inherits: false`, or each change restyles every level and register cell below
  (the clock's did, every frame, at idle). Check idle with `IDLE=1 node experiments/regwake.js out/cascade.html`.
- Touch-only work (registers, declarations, read-backs) goes in `@media (pointer: coarse)` blocks after the base rule
  (`TOUCH_REGS` in gen.py), so a desktop doesn't compute it every pass. An `animation-*` list shorter than
  `animation-name` repeats: write every list out in full.
- Registers read back a hair off: compare with a margin (a floor portal's y is not exactly 0).
- The camera constants (`PERSP`, `PITCH`, `EYE`, the zones `ZX`, `ZY`) live in `gen.py`; `tools/lib.js` and build.py
  (the zone cells' cursor classes) read them from the engine's consts; the muzzle (`MUZZLE`) is in `gen.py` and `build.py`.
- `#app` is the page's only focusable element (a `<button>`, autofocused): Space on it is the one key whose hold CSS
  sees (`:active`; it does nothing since the jump went, 2026-12-16; its release's click must not pass for Enter). Weapons and reset are plain elements on purpose: a focused control would take Space and the arrows.
  No text field: on macOS a held letter opens the accent menu, and a field takes the arrows (ARCHITECTURE §2 has what
  was tried: a key font, a password field, a link). Letters and digits can't be read.
- Enter clicks `#app`, which toggles the popover `#jp` (the next gun). Space's release and mouse clicks toggle `#jp`
  too, and #LT tells those apart by `--kbh`/`--mph` (Space's and the pointer's press, held 0.12 and 0.3 s past the release
  by a delayed transition, ui.css). (Any click on `#app` resets its `:active`: Enter ends a held Space.)
- The arrows are latched (ARCHITECTURE §2; `RUNMIN`, `BRIDGE`, `RELEASE`, `LATCH` in `gen.py`): check changes with
  `node tools/keys.js out/cascade.html` (a keyboard-like 500 ms repeat delay; `tools/lib.js` `hold(t, key, ms, {delay})`).
- A tap the harness sends must last a frame or more (`lib.js` `tap`: 80 ms): a keydown and keyup with no gap fall
  between two frames and CSS never sees them.
- Platforms (`PLATS` in `gen.py`) are the level's `lv-block` rules (`levels/*.css`, read by `src/level.py`; axis-aligned):
  add them freely. Each body has its own number of platform slots (`NSL[i]`, plane groups `Pa`, `Pb`, …) filled per
  pass with the platforms it's near (`sl_near` on `#LW`, `plat_face`: rules on `#L0`, `M.DYN`), so a platform costs a
  term and a rule test per slot and body, not a plane group (ARCHITECTURE §3). The build computes each body's count
  from how many blocks one point is within its reach of and prints them: packed blocks (a stair, a doorway's three)
  cost a slot each beyond 2. A body's shade under them is a register (`SH<i>`, `shade_expr`). The faces are drawn
  once per scene copy (not one against a room surface or covered by a neighbour: `level.drawn()`); bake.py rebakes. After changing platforms or the slots:
  `node tools/plats.js out/cascade.html` (`XPAIR=1`, `XSTAIR=1` builds add test geometry: a near pair, a stair).
- Speed: compare walking against main's build with `tools/walkcost.js` through `../shared/js/ab.js` (interleaved).
- Touch (`@media (pointer: coarse)`, `--tm`; ARCHITECTURE §2 "Touch"): the pads are range inputs (Blink's slider
  takes its own finger's touches; everything else is one gesture per page), swung between two poses once per frame by
  a pass counter (`.tpz`); the value says which axis it measured. A finger shows only by moving (`TSTALE`). The pads
  live outside `#app` (`timeline-scope` on `body`); the HUD overrides are at the end of ui.css. The top bar's grid
  cells are `.qt`, the bottom's `.q`: select tiles by both classes (`.gr .q.q1`). On touch taps toggle the popover; the quality picker is a column at the right edge under the bar (anything over the view
  takes taps from aiming); `minimum-scale=1` keeps a phone's layout viewport at its width. Touch tests must jiggle fingers in
  both axes: CDP's move cadence aliases with the pose.
- A render surface (a window) under perspective is rastered at the device scale, not its size on the screen: the
  windows are supersampled by `K` (`WSS`, `WMAX` in `gen.py`), the discs by `DSS` (`build.py`); ARCHITECTURE §4.
- Anything that animates every frame: `will-change: transform` (or Chrome re-rasters a turning layer under perspective
  every frame), images in rules without `var()` (through a `var()` every restyle repaints), one layer, no mask or blend
  mode. Check raster and draw time with `experiments/profile.js`, throughput with `experiments/walkab.js`.
- A page property must not reuse an engine name: `--X0`, `--Y1`… are body registers (position of body 0, 1); a
  window property named `--X0` silently moved the camera and broke the bodies. The window's box is `--wx0`…
- Portal windows nest `REC` levels (gen.py, default 3): each level is another copy of the room in the DOM (the far
  portal's copy is `display: none`), so render CSS that should apply to the eye's view only must say `.cam>`. Copies within
  a copy are `.lo` (gen.py `LOD`): no body shadows or shade, discs facing a fixed point; keep new per-frame work out of them.
- Textures: `__TEX_<name>__` in ui.css is `../css-physics/textures/derived/<name>-color.jpg` (CC0, sources in
  `../css-physics/textures/SOURCES.md`). The static faces (room, blocks) use `__TILE_<name>__`, `textures/<name>.jpg`,
  one tile per face type made by `node textures/tiles.js` from those textures and the layer recipes in it: a face whose
  background mixes an image with gradient or blend layers is re-rastered on every frame of a walk (ARCHITECTURE §4),
  so change a face's look in `tiles.js` and rerun it, not in ui.css. Check raster with
  `node experiments/rastercost.js page.html[+x.css]` (idle, walk, turn; `Q=lo` a preset).
- Portal windows off screen aren't styled (`--wof`, content-visibility); after changing the camera or the windows:
  `node tools/wincull.js out/cascade.html` (and `out/rooms.html`).
- Face culling (levels with more than 8 blocks): `src/cull.py` computes which faces each floor cell can see, cached in
  `levels/<name>.cull.txt` (commit it with the level; ~30 s for rooms). After changing it, the level or the cells:
  `node tools/facecull.js out/rooms.html` (ray casts against the page's rules, ~30 s).
- Never put a bare `:is(list)` (or any selector whose last compound has no class or id) in a rule: Blink tries it on every
  element restyled, the engine's included; to switch many elements on a value, set a flag on their parent and give each
  element a one-condition rule. Check with the trace's `SelectorStats` (DevTools' selector stats). And every custom
  property computed per frame must be registered `inherits: false` (an unregistered one inherits).
- No sound effects in the game (removed 2026-12-16: not worth its cost). How it was done, what it cost and how to bring it back:
  `docs/SOUND.md`; what else was tried: `experiments/sound/README.md`. (The show page's music is another mechanism, which
  costs nothing per frame: `music/README.md`.)
- Baked lighting: `src/bake.py` ray-traces the platforms' shadows and ambient occlusion into a lightmap per static
  face (ARCHITECTURE §4), cached per level in `levels/<name>.baked.css`. Changing a level or bake.py rebakes on the
  next build (~2 s for the lab, ~20 s for rooms): commit the new `.baked.css` with it. Which platform faces are drawn
  (and baked) is `level.drawn()`, shared by gen.py and bake.py.
- RTB (the playtest page): `PLATS` holds cssgraph inputs once the program exists (`PLATS0`: the level's numbers, what
  the build bakes and the tools read), so new code that uses a platform's numbers in Python (`min`, `if pt['bot'] > 0`,
  a dict keyed by geometry) breaks only the RTB build: build `make playtest` too, and branch on `RTB` for what can't be
  computed per pass. A press within 0.3 s of the click-to-play click is that click's (`--mph`): harnesses wait 0.5 s.
- The playtest page's start screen and level CSS box (`src/lcss.html`, three parts: a hidden checkbox `#ptgo` before
  `#app`, the start screen `.pts` in the arena with "play", a label for it, and the box after `#app` at page.html's
  `<!--LCSS-->`; `src/lcss.css`; added by build.py when RTB is on; the lab has none). Until play, `#ptgo` is unchecked:
  the screen covers the game, `--rst` is held, "click to play" is hidden. Play's press focuses `#app` (it's inside the
  button), so one click starts the game; it sits in the view's dead zone, so the pointer left there doesn't turn it.
  "◂ level" (top left) unchecks it again. The box is a `<style contenteditable="plaintext-only">` after the engine's
  styles, outside `#app`, placed over the screen's gap in the arena's units. The page applies what's pasted, so the
  `#INI{…}` at the end of the editor's Level CSS sets the start state reset returns to (its `lv-*` rules match nothing).
  It's the one element besides `#app` that takes the focus, while it's edited. `tools/lib.js` opens the page past the
  start screen (checks `#ptgo`, box empty) unless `{startScreen: true}`, as playtest.js does. Plain `contenteditable` won't do: Enter and a
  rich paste insert elements, and a `<style>` reads only its own text nodes. (Not `.lv`: that's the engine's levels.)
  Even so, text inserted as by an input method (Playwright's `keyboard.insertText`) turns each newline into a `<div>`,
  and a paste's trailing newline becomes an empty one: test with a real paste (the clipboard, Control+v) or typed keys.
  After changing it: `node tools/playtest.js`, and `tools/focus.js`, `tools/quality.js`, `tools/touch.js` on
  `out/playtest.html`.
- A press on anything in `#app` outside the grid makes `#app` `:active` (as Space does) and its click toggles `#jp`
  (Enter's next gun): mark it the pointer's, as `.qset` and `.fz` do (`--mp`, `--mph`, and no `--kbw`, `--kbh`).
- Quality presets (ui.css "Quality presets"): hidden radios before `#app`, rules `#q…:checked ~ #app …`. A new
  per-frame feature gets its line in each preset that should drop it; `tools/quality.js` checks what each draws.
- Label new CSS (`lbl.section` / `lbl.group`, `/* === … === */` in ui.css).
