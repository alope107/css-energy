# riftlab.css (css-fps)

A first-person physics sandbox in pure CSS: walk and jump (WASD, Space, E) over platforms, a tractor gun that picks
up and launches bodies, a rift gun that opens two portals bodies and the player pass through. `src/gen.py` generates the engine (a
fork of css-physics's `gen3d.py`); `src/build.py` builds the page. Read `docs/ARCHITECTURE.md` first.

## Hard rules
- The page contains **no JavaScript**. JS is fine in `tools/` and `experiments/` (harnesses only).
- Chrome only (it needs `if()`, `field-sizing` and typed arithmetic).
- The solver is css-physics's `../css-physics/src/rigid3d.py` (broadphase, narrowphase, solve, final state, optimizer,
  emit/render helpers; `rigid3d.css` for shared page CSS, `simp.py` for calc()): `gen.py` builds the model and calls
  it, with hooks for what the game needs (the broadphase's `plane_mask` for portal holes and the platforms' finite
  faces, its `planes` for the platforms' plane groups, the ray cast's `skip`).
  A change there reaches css-physics too: run its smoke test as well (`../css-physics/CLAUDE.md`).
- Test in headless Chromium yourself; report the smoke test's lines.

## Commands (in css-fps/)
- `make page`: `out/riftlab.html` (PLAIN: carries the `<!--BODYINFO-->` the tools read; ~2 s; written to a temp file and
  renamed, so a server never sends half a page; a build stamp, commit + time, shows top right). `make dist`: the same
  without it, in `dist/index.html`.
- `make smoke` (~60 s): `tools/smoke.js`, pass/fail: settle, W walk (no pause) and D strafe, Space walk and Space +
  A, the gun keys (also after an arrow moved the caret), jump, the step's side and top, jumping onto and off a
  dropped box, look, tractor pick and launch, a portal shot, a box thrown through a portal, a portal under the
  sleeping stack, the player through a floor portal, reset. The walking distances scale with the measured frame rate
  (physics runs at most two steps a frame). Skipped while nothing changed;
  `RERUN=1` forces it. Real time: run nothing else beside it.
- `node tools/touch.js out/riftlab.html` (~60 s): the touch controls on a phone viewport, real touch input (two-finger
  walk and look, the buttons, jump while walking, tool bar, portal where tapped, tractor), pass/fail. Run it after
  changing input, the HUD, the pads or the grid.
- `node tools/play.js out/riftlab.html`: a scripted session printing the state and saving screenshots in `out/`.
  `tools/throw.js`, `tools/portal.js`: one scenario each, step by step.
- `node tools/cost.js out/riftlab.html`: style, layout and paint per frame, idle, walking and turning.
  `node tools/restyled.js out/riftlab.html`: which elements restyle per pass while walking.
- `tools/lib.js`: open a page, read registers from `#LS` (`state`), hold a key like a keyboard (`hold`), log the
  player per frame (`startLog`/`stopLog`), the look now (`look`), the mouse position that puts the crosshair on a
  world point (`aim`: tests aim by turning the view), project a world point through the camera (`project`), click,
  press an element (`press(t, '.gr .q.q1')`: a weapon tile).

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
- The focus is the text field `#kb` inside the `<button id="app">` (ARCHITECTURE §2): Space's keydown bubbles to the
  button, which holds it `:active` (the one key hold CSS sees), and the other keys type into the field. The grid is a
  `<label for="kb">`, so a click gives the field its focus back. Weapons and reset are grid cells: a focused control
  would take the keys. The arrow keys move the field's caret and do nothing else.
- The key font (`src/keyfont.py`, built and inlined by build.py) has one bit per key in `KEYS` (gen.py imports `KEYS`,
  `UNIT`, `BASE` from it). 8 keys = 256 states; a 9th would pass the 32,767-unit advance limit at these sizes. Chrome
  rejected a WOFF2 of it (all glyphs blank), so it's WOFF.
- WASD are latched (ARCHITECTURE §2; `RUNMIN`, `BRIDGE`, `RELEASE`, `LATCH` in `gen.py`): check changes with
  `node tools/keys.js out/riftlab.html` (a keyboard-like 500 ms repeat delay; `tools/lib.js` `hold(t, key, ms, {delay})`).
- Platforms are `PLATS` in `gen.py`: each face is a finite plane (`plat_mask`), drawn once per scene copy. A face
  against a room wall is left out. Each face is a plane group per body: every awake body tests all of them at L0.
- Speed: compare walking against main's build with `tools/walkcost.js` through `../shared/js/ab.js` (interleaved).
- Touch (`@media (pointer: coarse)`, `--tm`; ARCHITECTURE §2 "Touch"): the pads are range inputs (Blink's slider
  takes its own finger's touches; everything else is one gesture per page), swung between two poses once per frame by
  a pass counter (`.tpz`); the value says which axis it measured. A finger shows only by moving (`TSTALE`). The pads
  live outside `#app` (`timeline-scope` on `body`); the HUD overrides are at the end of ui.css. The top bar's grid
  cells are `.qt`, the bottom's `.q`: select tiles by both classes (`.gr .q.q1`). Touch tests must jiggle fingers in
  both axes: CDP's move cadence aliases with the pose.
- Label new CSS (`lbl.section` / `lbl.group`, `/* === … === */` in ui.css).
