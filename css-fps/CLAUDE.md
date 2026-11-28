# riftlab.css (css-fps)

A first-person physics sandbox in pure CSS: walk with the arrow keys, a tractor gun that picks up and launches
bodies, a rift gun that opens two portals bodies and the player pass through. `src/gen.py` generates the engine (a
fork of css-physics's `gen3d.py`); `src/build.py` builds the page. Read `docs/ARCHITECTURE.md` first.

## Hard rules
- The page contains **no JavaScript**. JS is fine in `tools/` and `experiments/` (harnesses only).
- Chrome only (it needs `if()` and `scroll-initial-target`).
- `gen.py`'s narrowphase, solve, inliner, inheritance and shared-name sections are css-physics's code, copied
  (marked `==== from css-physics`): a fix there probably belongs in `../css-physics/src/gen3d.py` too, and the
  other way round. `simp.py` is imported from `../css-physics/src`, so a change there reaches this page.
- Test in headless Chromium yourself; report the smoke test's lines.

## Commands (in css-fps/)
- `make page`: `out/riftlab.html` (PLAIN: carries the `<!--BODYINFO-->` the tools read; ~2 s). `make dist`: the same
  without it, in `dist/index.html`.
- `make smoke` (~30 s): `tools/smoke.js`, pass/fail: settle, walk and turn, tractor pick and launch, a portal shot,
  a box thrown through a portal, the player through a floor portal, reset. Skipped while nothing changed;
  `RERUN=1` forces it. Real time: run nothing else beside it.
- `node tools/play.js out/riftlab.html`: a scripted session printing the state and saving screenshots in `out/`.
  `tools/throw.js`, `tools/portal.js`: one scenario each, step by step.
- `node tools/cost.js out/riftlab.html`: style, layout and paint per frame, idle, walking and turning.
  `node tools/restyled.js out/riftlab.html`: which elements restyle per pass while walking.
- `tools/lib.js`: open a page, read registers from `#LS` (`state`), hold an arrow key with autorepeat (`hold`),
  project a world point to page px through the camera (`project`), click, press a slot.

## Gotchas
- Page classes must not reuse the engine's: `.w<i>` (body wrappers), `.b<i>`, `.s<i>` (shadows), `.d<i>` (discs),
  `.k<k>` (walls). The weapon slots were `.s0`… once and took the shadows' margins.
- Anything the eye changes every frame is a non-inherited property with explicit `inherit` where it's used (§4);
  an inherited one restyles all three scene copies.
- Registers read back a hair off: compare with a margin (a floor portal's y is not exactly 0).
- The camera constants (`PERSP`, `PITCH`, `EYE`) live in `gen.py` and `tools/lib.js`'s `project` reads them from
  BODYINFO; the muzzle (`MUZZLE`) is in `gen.py` and `build.py`.
- Weapons and reset are non-focusable elements on purpose: a focused control would eat the arrow keys.
- Label new CSS (`lbl.section` / `lbl.group`, `/* === … === */` in ui.css).
