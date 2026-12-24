# { Cascade } (css-fps)

A first-person physics sandbox in pure CSS: walk and strafe (arrows) among platforms (no jump: their tops are reached
through portals), a tractor gun that picks up and launches bodies, a rift gun that opens two portals bodies and the
player pass through. `src/gen.py` generates the engine (a fork of css-physics's `gen3d.py`); `src/build.py` builds the
page. Read `docs/ARCHITECTURE.md` first.

## Hard rules
- The page contains **no JavaScript**. JS is fine in `tools/` and `experiments/` (harnesses only).
- Chrome first, and Firefox 162+ must keep working, **at no cost to Chrome**: what Firefox needs goes in blocks Chrome
  drops (`@supports not (top:if(else:0))`, `@supports not (scroll-initial-target: nearest)`), never in rules Chrome
  applies. `src/ffcompat.py` (build.py runs it) writes a fallback after every rule with an `if()` and fails the build on
  one it can't make: a new keyword `if()` (a `display`, an animation name) needs its flag in one of its kinds (its
  docstring; ARCHITECTURE §7). After changing the page, also run smoke in Firefox (below).
- The solver is css-physics's `../css-physics/src/rigid3d.py` (+ `rigid3d.css`, the stages and the physics settings in `src/solver/`, on
  `../shared/py/cssgraph/`): `gen.py` builds the model and calls it, with hooks for the game (the broadphase's
  `plane_mask` for portal holes and out-of-reach platform faces, `planes` and `M.DYN` for the platforms' groups; the ray
  cast's `skip`). A change there reaches css-physics too: run its smoke test as well (`../css-physics/CLAUDE.md`).
- Test in headless Chromium yourself; report the smoke test's lines (and Firefox's, below).

## Build (in css-fps/)
- `make page`: `out/cascade.html`, the lab (`levels/lab.css`), PLAIN (carries the `<!--BODYINFO-->` the tools read;
  ~2 s; written to a temp file and renamed; a build stamp, commit + time, top right). `make dist`: without BODYINFO,
  `dist/index.html` + `playtest.html` (`/playtest`) + `editor.html` (`/editor`) + `show.html`.
- Levels are CSS files in `levels/` (format and costs: `levels/README.md`): `make out/<name>.html` builds
  `levels/<name>.css` (`out/rooms.html`: the six-room test level); `LEVEL=levels/x.css` for `src/build.py`/`gen.py`.
- `make playtest`: `out/playtest.html`, `RTB=10`: 10 block slots read from `#INI` (`--iB<k>…`, the editor's Level CSS),
  so a pasted level's blocks apply (ARCHITECTURE §3 "Runtime blocks"); start level `levels/playtest.css`.
  `LEVEL=x.css RTB=10` builds any level that way (the lab so built passes smoke and plats.js, which need its seven
  bodies; playtest.css has eight). RTB code must leave other levels' engines unchanged: compare gen.py's output with
  main's after touching it.
- `make editor`: `out/editor.html`, the level editor (`editor/gen.py`, `editor/README.md`; no JavaScript: drags are
  `:active` + `:hover` read by `:has()`, values latched by 999999 s transitions). Its two latch rules and why it's fast
  are in gen.py's docstring: keep them. Firefox: gen.py `FF_OWN` lists the rules whose `if()` reads a flag computed on
  the element itself (ARCHITECTURE §7); editor.js's first check fails a new such rule missing from it.
- `make show` (~3 s): `out/show.html`, the presentation page (`SHOW=1`, `src/show.py`, settings `timeline.json` via
  `src/timeline.py`, level `levels/show.css`); `make show-watch` rebuilds on save. Its music: `music/README.md`;
  `timeline.json` times can be song cues (`"sax+6"`) from `experiments/song/cues.py` (a venv: its README).
- Test geometry added to the lab (gen.py): `XPAIR=1` (two blocks 20 apart), `XSTAIR=1` (a stair: four slots),
  `XPLATS=n` (pillars, for cost A/Bs), `XBLOCKS=n` (small floor blocks); e.g. `XSTAIR=1 PLAIN=1 python3 src/build.py
  out/stair.html` (lightmaps cached beside the page).

## Checks (pass/fail; `PASS name: …`/`FAIL name: …`, then `PASS n/n` or `FAIL k of n: …`)
- `make smoke` (`tools/smoke.js`; its header lists the checks): skipped while nothing changed, `RERUN=1` forces it. On
  frames it issues itself, several checks at once, so it runs beside anything (`../shared/README.md#checks-on-issued-frames`;
  `FPS=20` or `FPS=uneven` draw them as a loaded machine would: a new check should pass there). `walk live` and `guns
  live` are the same checks in real time, for smooth scrolling and the compositor's wheel. `PUMP=0`: all in real time, one
  at a time. `node tools/smoke.js out/cascade.html step,platform 6`: named checks, 6 times each. A fresh page per check; a
  harness error fails only its check.
- `make show-check` (`tools/show.js`, on frames too, make-skipped): the show from the start page through each step
  at its timeline time to the controls, and the song, in real time (not loaded before the click, playing after). Run it after
  changing `show.py`, gen.py's `SHOW` parts, the page's classes or variables show.py styles (camera, room, HUD, gun,
  grid), or the solver: a rename breaks the show without an error.
- `make invariants` (`SEEDS=1-8`, `FAMILIES=…`; `make invariants-quick`: seeds 1-2; not real time): css-physics's invariant
  checker on the lab, `tools/invariants.js`, scenes stepped one step at a time; failing scenes get a page
  (`out/inv/seed<k>-<scene>.html`), the run `out/inv/report.html`. Run it after changing the solver, the platforms'
  contacts or anything named like an engine register (the `--q<c>x` clash reset every cube upright; it fails `spin`).
- Firefox: `BROWSER=firefox node tools/smoke.js out/cascade.html` (~10 min, not make-skipped; Firefox runs one physics
  step a frame), and any `tools/lib.js` tool that needs no CDP (not the tracing, screencasting or touch ones), editor.js
  and playtest.js included. `FIREFOX=/path`, else the newest in `~/pw166/browsers` (install line: ARCHITECTURE §7).
  Space is the next gun there too (no `:active` on Space: bugzilla 68851); smoke expects it (`SPACE`). Not
  `editor-touch.js` (CDP touch). The tools paste with `lib.js` `setClip` and read a copy with `copied`.
- WebKit: `BROWSER=webkit WEBKIT=27.3 node tools/smoke.js out/cascade.html step,look`: to look at a Safari question, not a check that
  must pass (Safari isn't supported: ARCHITECTURE §7, WebKit; it runs at half speed or less).
- Run after changing what each covers (`node tools/<name>.js [page]`, page `out/cascade.html` unless said):
  - `playtest.js` (~1 min): the editor's Level CSS pasted into the playtest page (new, moved, switched-off blocks, a
    removed body, a portal on a pasted wall).
  - `editor.js` (~2 min): real drags, the view's turns, the copied Level CSS built as a level. `editor-touch.js`
    (~40 s): tap-then-tap on a phone, upright and sideways. Drag cost: `ab.js -p movems 'node tools/editorcost.js {}'`.
  - `touch.js` (`make touch-check`, in the root's `make check`: on issued frames, each check on its own page; named checks
    as smoke's: `node tools/touch.js out/cascade.html apart,ties`): touch controls on a
    phone viewport (input, the HUD, the sticks, taps). After changing `src/sticks.py` or `../shared/py/fingers.py`, also the
    controls alone, at the device scales phones have (its arithmetic is in device px):
    `python3 experiments/touch/sticks-page.py && node experiments/touch/sticks.js` (~35 s), and on the Android emulator
    `experiments/touch/sticks-android.js` (its header).
  - `make sim-check` (in the root's `make check`): css-physics's simulation of a page without a browser
    (`../css-physics/tools/lib/sim.js`, behind `tools/invariants.js --sim`) steps this page as Chrome does. It breaks when gen.py
    writes something the simulation doesn't know: teach it there.
  - `focus.js` (~20 s): "click to play". `quality.js` (~30 s): the quality picker and what each preset draws.
    `apart.js` (~40 s): a shot onto the other portal lands beside it, two shot into a corner stay `PMARG` clear of it.
  - `wallportal.js out/rooms.html` (~1 min) and `innerwalls.js` (~3 min, the playtest page): portals on walls (the rift
    shot, the crossing, the slots' holes, the windows). Judge views with GPU compositing (`GPU=1`): the tools'
    software compositing draws portals on both sides of a wall right where a GPU showed flat fills, and drops some
    block faces (`bugs/`: the 3D split).
  - `plats.js` (~1 min): bodies on and against every platform (platforms, the slots).
  - `carry.js` (~1 min): the tractor through portals. `ghost.js`: a body partway through drawn out of the other.
    `bob.js [drop] [body] [x]`: bodies dropped/thrown into floor portals, logged per frame (the portals' physics).
  - `lid.js` (~20 s): a lone portal's lid, and the opening: both lids shut on a shot of either and open together, on the
    compositor alone. To see it: `MODE=first|move|one SHOTS=dir AT=0,50,100,… node tools/opencost.js page.html`.
  - `winmask.js` (~15 s; + `out/rooms.html`): no mask layer on an open window (the windows' CSS).
    `experiments/cropbox.js out/cascade.html 1500` (~1 min): the windows' box on the screen (`--wx0`…, `K`) against
    brute force at random poses.
  - `wincull.js` (+ `out/rooms.html`): off-screen windows (the camera, the windows). `facecull.js out/rooms.html`
    (~30 s): face culling.
  - `blank.js` (~1 min a case; named cases: `node tools/blank.js out/cascade.html ww,wf`; at a Mac's 2x: `DPR=2
    SIZE=1512x860`): no wall or ceiling is drawn without its tile or its picture through a crossing, with raster slowed so
    that it's late (GPU compositing, real time, read from a trace). After changing the faces' images, the windows or what
    moves on the compositor. `SELF=1`: its own checks, each fault provoked. It also reads a trace recorded elsewhere.
    ARCHITECTURE §4 "The flash".
  - `keys.js`: the arrows' latch, with a keyboard's 500 ms repeat delay.
  - `turn.js floor|wall|ceil [runs]`: the view through a crossing (`SAVE=1` keeps frames). `flash.js out/cascade.html
    12`: one-frame flashes walking through a wall portal.
  After changing the playtest page's start screen or box: `playtest.js`, and `focus.js`, `quality.js`, `touch.js` on
  `out/playtest.html`.
  `focus`, `quality`, `apart`, `wallportal`, `innerwalls`, `plats` and `wincull` run on issued frames as smoke does (`PUMP=0`:
  in real time): no load fails them, so start them together. The rest play in real time, one at a time.

## Diagnostics
- `tools/lib.js` is the harness library (its exports are commented: `open`, `openAt(page, {ix6: -420, …})` with
  `#INI` names without dashes, `ready`, `waitPhys`/`until` (physics time: at most two 1/60 s steps a frame), `state`,
  `hold`, `walkUntil` (an arrow held until something is true: use it for a walk, not `hold` with a time), `seen` (something
  that passes by, looked for on every frame: `until` reads 40 ms or more apart), `aim`, `face`, `press`, `wheel`, `gun`, `TWO`/`ROOMS_TWO`: the game starts with no portals, so a harness that
  needs a pair opens with these). `GPU=1`: GPU compositing on SwiftShader instead of software (`GPU_ARGS` adds flags). A Mac's 2x
  is `--force-device-scale-factor=2` and Playwright's `deviceScaleFactor: 2` together: the second alone tells the page, and
  headless Chrome draws at 1x (`HIDPI=1` in `tilemem.js` and `flicker.js`, `recplay.js`, `recstep.js`: still so).
- Cost, interleaved through `node ../shared/js/ab.js -p <field> 'node tools/x.js {}' a.html b.html`: `walkcost.js`
  (walking, against main's build; `TWO=1`: with the portal pair open; `INI=ix0=60,iYT=0.7`: other start values), `movecost.js` (all bodies moving), `experiments/rovercost.js`,
  `experiments/ballcost.js`, `experiments/shadecost.js`. `opencost.js`: a portal's opening (`MODE=first|move`; counts
  the elements restyled too, which load can't change). `tools/cost.js`: style/layout/paint per frame.
  `stepab.js [scene] a.html b.html`: the same frames in each page, the clock moved by hand: thread ms per frame as a ratio (steady at load
  90, where walkcost isn't), elements restyled, and whether the registers and (`SHOTS=dir`) the pixels are the same.
  `tools/restyled.js` (`IDLE=1`, `STRAFE=1`, `CORNER=1`, `TOUCH=1`, `RAW=1`): which elements restyle per pass.
  `experiments/elemcost.js`: ms per pass by element (a guide; confirm with an A/B). `experiments/rastercost.js`,
  `profile.js`, `walkab.js`: raster, draw, throughput. Portal views: `docs/PORTAL_COST.md`.
- Slow devices (ARCHITECTURE §5 "Slow devices"): `node experiments/lowend.js a.html[+x.css] ...` (`Q=min` default,
  `CPU=4` CPU throttling, `ROUNDS`): fps, physics speed, ms per s by stage, `pergame` (main-thread CPU ms per second of
  game time; `ab.js -p pergame`). Every page runs 60 physics steps a second (`RATE`, css-physics `solver/settings.py`; 90 until
  2026-12-22: `RATE=90` builds the old one, for A/Bs). The tools read the page's `RATE` and `SLEEP_K` from BODYINFO
  (`lib.js` `rateOf`, `sleepK`): a harness that counts steps or tests the sleep counter must use them.
  `experiments/drawsplit.js`: the compositor's draw by event.
- Looking: `tools/play.js` (scripted session + screenshots), `experiments/levelview.js` (viewpoints),
  `experiments/shoot.js` (where shots land), `experiments/pose.js` (one camera pose held), `experiments/flicker.js` +
  `flicker.py` (crossings screencast, odd frames flagged; the corner's: `cor`, `corb`, `cord`, `ca1`…),
  `experiments/tilemem.js` (tile memory, missing tiles; `LIGHT=1`, or its trace buffer fills before the crossing),
  `experiments/step60.js out/cascade.html wwo,cor,fw` (a crossing at an exact 60 fps however slow the machine, on issued
  frames; `HZ=uneven`, `HITCH=ms`, `DPR=2`, `MAC=1`: a Mac's Graphite; it checks each frame's page time. Chrome waits for
  raster there, so a fault in its frames is geometry or state, never a late tile: `tools/blank.js`),
  `experiments/telltale.py` (`out/telltale.html`: loud colours where nothing should ever show, so that a flash on a screen
  we can't trace says what was missing; `out/quiet.html`: colours that hide it; ARCHITECTURE §4 "The flash"), the rover:
  `experiments/rover_preview.py`, `selfview.js`, `roverturn.js`, `roverprobe.js`.
- Frame recorder (`tools/rec/`): `make rec` serves http://localhost:8767/rec.html, the game in a frame (any page in
  `out/`) capturing its own tab; S saves the last seconds to `captures/<time>/`: `f0001.jpg`… (every frame drawn),
  `sheet-NN.jpg` (contact sheets), `frames.json` (times, the state row each frame most likely shows, a row or two
  late), `state.json` (`#INI` registers, camera, windows, keys per animation frame). `view.html` steps through and
  saves marks and `notes.json`. **When the user hands over a capture, read its `notes.json` and marked frames first.**
  `node tools/rec/repro.js captures/<name> <frame>` prints the frame as a `pose.js` command (`RUN=1` redraws it
  headless; `GPU=1` as a GPU draws: software compositing has its own 3D-split bug). `GPU=1 node experiments/recplay.js
  captures/<name>` replays the camera and traces frames with missing tiles (`FROM=`/`TO=`; timing doesn't carry
  over). `xvfb-run -a node tools/rec/test.js` (~40 s, headful): pass/fail end to end.

## Gotchas
- Page classes must not reuse the engine's: `.w<i>` (body wrappers), `.b<i>`, `.s<i>` (shadows), `.d<i>` (discs),
  `.k<k>` (walls). Nor page properties its names: `--X0`, `--Y1`… are body registers (the window's box is `--wx0`…).
- A portal window stays a circle squashed by its transform: no elliptical `border-radius`, no `clip-path`, also while
  it opens (its lid does that). Either makes Chrome cut it with a mask layer repainted every frame beside a corner, and a late tile of the mask
  erases the window (ARCHITECTURE §4 "The window's cut"; `winmask.js`).
- What a press, a key or a hover says is a flag set on the engine's element that reads it (`#app:has(…:active) #LC{--mph:1}`), never an
  inherited one on `#app`: there each change restyles the whole page (~1000 elements in the lab with both portals; a click did it
  three times). `node tools/stepab.js` and `tools/opencost.js` count what restyles.
- **An element that isn't restyled, or is locked, keeps its values** (ARCHITECTURE §3 "What each pass computes"). The levels and the
  register cells are locked on a pass without a step, the cells of a body asleep and the portals' until a shot, so something new that
  must be written on another pass has to open the lock (`--go`, `--wt` on `#LT`), or it's never written. A new register goes in
  its group in `REGS` (two to a cell, and a cell belongs to one group: gen.py `_owner`).
- An animation that sets a custom property goes on an element with no heavy declarations of its own (`#LC`, `#LR<k>`, `.prt`): Blink
  works an animated element's declarations out twice. A child takes the values with an explicit `inherit`.
- A register that holds a time must be able to hold it exactly (`CLOCK`: `--now` starts at 1, not 0), and one that wraps must not
  reach the ends of its range (`K`): ARCHITECTURE §2.
- An explicit `inherit` on the engine's elements is written with gen.py's `take()`, which gives WebKit its inherited copy
  (ARCHITECTURE §7).
- Explicit `inherit` reads the parent (wrapping `.cam` in `.look` moved the camera to the origin until `.look` passed
  the eye on), and an element whose own values change recalcs all its children if one inherits explicitly.
- Anything that changes every frame is a non-inherited property with explicit `inherit` where it's used (§4): an
  inherited one restyles all three scene copies, or (an engine register read back on `#LS`) every level and register
  cell below. Every custom property computed per frame must be registered `inherits: false` (an unregistered one
  inherits). Check idle with `IDLE=1 RAW=1 node tools/restyled.js out/cascade.html`.
- Touch-only work (registers, declarations, read-backs) goes in `@media (pointer: coarse)` blocks after the base rule
  (`TOUCH_REGS` in gen.py). An `animation-*` list shorter than `animation-name` repeats: write every list out in full.
- Registers read back a hair off: compare with a margin.
- Camera constants (`PERSP`, `PITCH`, `EYE`, zones `ZX`, `ZY`) live in `gen.py`; `tools/lib.js` and build.py read them
  from the engine's consts; the muzzle (`MUZZLE`) is in both `gen.py` and `build.py`.
- `#app` (a `<button>`, autofocused) is the page's only focusable element: Space on it is the one key whose hold CSS
  sees (`:active`; it does nothing, and its release's click must not pass for Enter). Weapons and reset are plain
  elements: a focused control would take Space and the arrows. No text field (macOS's accent menu, and it takes the
  arrows; ARCHITECTURE §2): letters and digits can't be read.
- Enter clicks `#app`, toggling the popover `#jp` (the next gun). Space's release and mouse clicks toggle it too; `#LT`
  tells them apart by `--kbh`/`--mph` (held 0.12/0.3 s past the release, ui.css). Any click on `#app` resets its
  `:active`. A press on anything in `#app` outside the grid does the same: mark it the pointer's, as `.qset` and `.fz`
  do (`--mph: 1`, `--kbh: 0`, on `#LC`). A press within 0.3 s of the click-to-play click is that click's: harnesses
  wait 0.5 s.
- The arrows are latched (ARCHITECTURE §2; `RUNMIN`, `BRIDGE`, `RELEASE`, `LATCH` in gen.py): check with `keys.js`. A
  harness tap must last a frame or more (`lib.js` `tap`: 80 ms).
- Platforms (`PLATS`: the level's `lv-block` rules, read by `src/level.py`; axis-aligned) cost a term and a rule test
  per slot and body, not a plane group (ARCHITECTURE §3): each body has `NSL[i]` slots, computed at build (packed blocks
  cost a slot each beyond 2). Faces are drawn once per scene copy (`level.drawn()`, shared with bake.py).
- RTB: `PLATS` holds cssgraph inputs once the program exists (`PLATS0`: the level's numbers), so Python that uses a
  platform's numbers (`min`, `if pt['bot'] > 0`, a dict keyed by geometry) breaks only the RTB build: build `make
  playtest` too, and branch on `RTB` for what can't be computed per pass.
- The playtest page's level CSS box (`src/lcss.html`, `src/lcss.css`; RTB only) is a `<style
  contenteditable="plaintext-only">` (plain `contenteditable` inserts elements; a `<style>` reads only its text nodes).
  `insertText` turns newlines into `<div>`s: test with a real paste (Control+v) or typed keys. `lib.js` opens the page
  past its start screen unless `{startScreen: true}`. (`.lv` is the engine's levels: don't use it.)
- Touch (`@media (pointer: coarse)`, `--tm`; ARCHITECTURE §2 "Touch"): the controls are `src/sticks.py`'s, on
  `../shared/py/fingers.py`. Nothing may let a finger pan (`touch-action`: an element's is its own and all its
  ancestors'): a gesture takes every finger's touches away. A thumb is nearly always down, and `:active`, `:hover` and
  clicks go by the first finger only, so anything new to press is a pair of sensors there. Ids SMIL listens to have no
  hyphens. The sticks live outside `#app` (`timeline-scope` on `body`) and outside `.tpz` (its inherited clock restyles
  what's in it every frame); the HUD overrides are at the end of ui.css. The pointer grid is off there: the top bar's
  tiles are `TOUCHTILES` (build.py). The quality picker is a row in the top left corner (nothing may lie where a thumb
  rests; anything over the view takes taps from aiming). A phone's address bar makes `100vh` taller than the page, which
  no desktop emulation shows: a change of layout goes through `touch.js`'s `layout` and `addressbar`; `minimum-scale=1`
  keeps a phone's layout viewport at its width.
- A layout cell's range must reach past every value it keeps: at the end of its range the read-back is a finished
  animation, and Chrome revives it a frame late (a kept value then sticks).
- Render surfaces under perspective raster at the device scale: windows are supersampled by `K` (`WSS`, `WMAX` in
  gen.py), discs by `DSS` (build.py); ARCHITECTURE §4.
- Anything animating every frame: `will-change: transform`, images in rules without `var()` (through a `var()` every
  restyle repaints), one layer, no mask or blend mode. In a clipped element (overflow, mask, clip-path), 3D faces that
  cut each other's planes lose pieces under software compositing (`bugs/chrome-software-3d-split-under-clip.html`).
- Portal windows nest `REC` levels (default 3), each a copy of the room: render CSS for the eye's view only must say
  `.cam>`. Copies within a copy are `.lo` (`LOD`): keep new per-frame work out of them. Off-screen windows aren't
  styled (`--wof`).
- Textures: `__TEX_<name>__` in ui.css is `../css-physics/textures/derived/<name>-color.jpg` (CC0,
  `../css-physics/textures/SOURCES.md`). Static faces use `__TILE_<name>__` (`textures/<name>.jpg`, made by
  `node textures/tiles.js`): a face mixing an image with gradients or blend layers re-rasters every frame of a walk, so
  change a face's look in `tiles.js` and rerun it, not in ui.css.
- Baked lighting (`src/bake.py`) and face culling (`src/cull.py`, levels with more than 8 blocks) are cached per level
  in `levels/<name>.baked.css` / `.cull.txt`, keyed by the level and the script's source: a change rebakes on the next
  build (rooms: ~20 s / ~30 s); commit the new files with it.
- Never put a bare `:is(list)` (or any selector whose last compound has no class or id) in a rule: Blink tries it on
  every element restyled. Set a flag on the parent and give each element a one-condition rule. Check with the trace's
  `SelectorStats` (DevTools' selector stats).
- Quality presets (ui.css "Quality presets"): hidden radios before `#app`, rules `#q…:checked ~ #app …`. A new
  per-frame feature gets its line in each preset that should drop it; `quality.js` checks what each draws.
- No sound effects (removed: not worth their cost; `docs/SOUND.md` has how they worked and how to bring them back).
- Label new CSS (`lbl.section` / `lbl.group`, `/* === … === */` in ui.css).
