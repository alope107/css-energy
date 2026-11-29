# riftlab.css (css-fps)

A first-person physics sandbox in pure CSS: walk with the arrow keys, a tractor gun that picks up and launches
bodies, a rift gun that opens two portals bodies and the player pass through. `src/gen.py` generates the engine (a
fork of css-physics's `gen3d.py`); `src/build.py` builds the page. Read `docs/ARCHITECTURE.md` first.

## Hard rules
- The page contains **no JavaScript**. JS is fine in `tools/` and `experiments/` (harnesses only).
- Chrome only (it needs `if()` and `scroll-initial-target`).
- The solver is css-physics's `../css-physics/src/rigid3d.py` (broadphase, narrowphase, solve, final state, optimizer,
  emit/render helpers; `rigid3d.css` for shared page CSS, `simp.py` for calc()): `gen.py` builds the model and calls
  it, with hooks for what the game needs (the broadphase's `plane_mask` for portal holes, the ray cast's `skip`).
  A change there reaches css-physics too: run its smoke test as well (`../css-physics/CLAUDE.md`).
- Test in headless Chromium yourself; report the smoke test's lines.

## Commands (in css-fps/)
- `make page`: `out/riftlab.html` (PLAIN: carries the `<!--BODYINFO-->` the tools read; ~2 s). `make dist`: the same
  without it, in `dist/index.html`.
- `make smoke` (~40 s): `tools/smoke.js`, pass/fail: settle, arrow walk (no pause) and turn, Space walk and Space +
  arrow, tractor pick and launch, a portal shot, a box thrown through a portal, a portal under the sleeping stack, the
  player through a floor portal, reset. Skipped while nothing changed;
  `RERUN=1` forces it. Real time: run nothing else beside it.
- `node tools/play.js out/riftlab.html`: a scripted session printing the state and saving screenshots in `out/`.
  `tools/throw.js`, `tools/portal.js`: one scenario each, step by step.
- `node tools/cost.js out/riftlab.html`: style, layout and paint per frame, idle, walking and turning.
  `node tools/restyled.js out/riftlab.html`: which elements restyle per pass while walking.
- `tools/lib.js`: open a page, read registers from `#LS` (`state`), hold a key like a keyboard (`hold`), log the
  player per frame (`startLog`/`stopLog`), the look now (`look`), the mouse position that puts the crosshair on a
  world point (`aim`: tests aim by turning the view), project a world point through the camera (`project`), click,
  press an element (`press(t, '.gr .q1')`: a weapon tile).

## Gotchas
- Page classes must not reuse the engine's: `.w<i>` (body wrappers), `.b<i>`, `.s<i>` (shadows), `.d<i>` (discs),
  `.k<k>` (walls). The weapon slots were `.s0`… once and took the shadows' margins.
- Explicit `inherit` reads the parent: wrapping `.cam` in `.look` silently moved the camera to the origin until
  `.look` passed the eye on. And an element whose own values change recalcs all its children if one of them
  inherits explicitly (Blink `ComputeDifference`).
- Anything the eye changes every frame is a non-inherited property with explicit `inherit` where it's used (§4);
  an inherited one restyles all three scene copies.
- Registers read back a hair off: compare with a margin (a floor portal's y is not exactly 0).
- The camera constants (`PERSP`, `PITCH`, `EYE`) live in `gen.py` and `tools/lib.js`'s `project` reads them from
  BODYINFO; the muzzle (`MUZZLE`) is in `gen.py` and `build.py`.
- `#app` is the page's only focusable element (a `<button>`, autofocused): Space on it is the one key whose hold CSS
  sees (`:active`). Weapons and reset are plain elements on purpose: a focused control would take Space and the arrows.
- The arrows are latched (ARCHITECTURE §2; `RUNMIN`, `BRIDGE`, `RELEASE`, `LATCH` in `gen.py`): check changes with
  `node tools/keys.js out/riftlab.html` (a keyboard-like 500 ms repeat delay; `tools/lib.js` `hold(t, key, ms, {delay})`).
- A render surface (a window) under perspective is rastered at the device scale, not its size on the screen: the
  windows are supersampled by `K` (`WSS`, `WMAX` in `gen.py`), the discs by `DSS` (`build.py`); ARCHITECTURE §4.
- Anything that animates every frame: `will-change: transform` (or Chrome re-rasters a turning layer under perspective
  every frame), images in rules without `var()` (through a `var()` every restyle repaints), one layer, no mask or blend
  mode. Check raster and draw time with `experiments/profile.js`, throughput with `experiments/walkab.js`.
- Textures: `__TEX_<name>__` in ui.css is `../css-physics/textures/derived/<name>-color.jpg` (CC0, sources in
  `../css-physics/textures/SOURCES.md`).
- Label new CSS (`lbl.section` / `lbl.group`, `/* === … === */` in ui.css).
