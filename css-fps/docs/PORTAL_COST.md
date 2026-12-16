# What the portal views cost, and what was tried (2026-12-16)

Question: can the portals' views be drawn dramatically cheaper and stay seamless (the view through a portal is the
other side exactly, and walking through it shows no change)?

Short answer: how a copy is projected isn't where the cost is. The most radical alternative, the copy placed in the
world behind a hole in the wall, gives the same pixels and no per-frame window work, but it isn't cheaper here. The cost
is **the layers of the copy you look into**: a fixed cost per layer and quad (not per pixel), and the rover (merged
today) is a third of the whole portal cost. Culling the nested windows nobody sees is exact (no pixel changes) but
gained nothing measurable: clipped away, they were already cheap to draw.

All numbers: headless Chromium (Playwright's), software compositing (no GPU on this machine), 1280×720, both portals
placed in the free corner (`experiments/portalcost.js`: A on the wall ahead, B on the wall to the right, which is off
screen at the start), interleaved rounds, unleased, load 2–12 from other sessions: read them as rough, the ratios as
the signal.

## Anatomy

| strafing, corner | style/pass | compositor draw/frame | fps | layers |
|---|---|---|---|---|
| today (REC 3) | 7.6 ms | 23–28 ms | 18–23 | 488 |
| no windows (flat discs) | 6.4 ms | 11–14 ms | 34–45 | 98 |

- The frame rate is bound by the compositor's draw (`SoftwareRenderer::DoDrawQuad`), not style. With windows it draws
  ~355 quads in ~66 render passes per frame; without, 65 quads in 5 passes.
- **Not the cause:** the window's render surface itself (an empty window, `.vc{display:none}`, draws like no window:
  4.3 against 4.3 ms at 640×360); the supersampling `K` (a `WMAX=1` build draws the same: the window's surface is
  200×292 px for 490×691 on screen); the copy's textures (flat-coloured copy walls draw the same); pixels at all (at
  640×360 the no-window frame's draw falls 11 → 3.4 ms, the windows' stays at ~16: a fixed cost per layer and quad,
  ~30 µs a layer in software compositing).
- **The cause:** each copy is another ~120 layers (rover ~40, boxes 36, platform faces 21, shadows 9, walls 6,
  spheres). In one copy the rover alone is ~175 of ~316 quads and 37 of 58 render passes (its treads, eyes, antenna
  and RTG flatten into surfaces: hiding them in the copies removes 20). The copy's walls are few quads but large.
- At the corner only A's window is on screen, and nothing of its nested windows (A within A, twice) shows inside it,
  yet both nested copies were styled and composited: two of the three copies drawn.
- On the GPU code path (SwiftShader) the viz CPU work per frame is 2.5–3.5 ms with copies against 0.7 without, and the
  impl thread's draw preparation 3×: the per-layer cost exists on a real GPU too; the fill can't be judged here.
- Style: windows are ~25% of a strafing pass (`rovercost.js` through `ab.js`, no windows 0.76×, load 9: noisy).

## Tried: the copy in the world behind a hole (no window)

The window's off-axis projection is by construction the eye's view of the copy placed behind the portal's plane. So
the copy can stay in the main 3D context: `.win` `preserve-3d`, no `overflow`, `perspective` or `K`, the copy moved
onto the wall's plane, and the wall given an elliptical hole (`mask-image`). `experiments/ws1.css` does it for the
corner (one level). The picture is the same, and sharper (the copy rasters at its true scale, no supersampling cap),
with no per-frame window math and no `K` steps.

But it draws **worse**: 24–30 ms a frame against 17–22 for windows (83 render surfaces, and at 640×360 still 25 ms):
the whole copy is drawn behind the wall (overdraw) and sorted in one 3D context with the room. It is also correct only
where the space behind the portal is empty: the room's own six surfaces. Behind a platform top lies the floor and the
block, behind a portal block (rooms) the next room, and two virtual rooms (and the levels within them) can overlap
where a grazing ray reaches both. On a real GPU (overdraw cheap, render passes and `K` re-rasters dear) it may win; it
can't be measured here. Not pursued.

## Cheaper, exactly: draw only copies that can be seen

- **Nested windows culled** (`NOF`, gen.py): in P's window the copy hides Q, so every window within it is P's again,
  seen from the copy's eye only through Q's ellipse. P's rectangle (its ellipse's box) is cast from that eye onto Q's
  plane; a projection keeps the ellipse inside the hull of the cast corners, so when their box misses Q's box (2 units
  of margin) nothing of P can show, and the window gets `content-visibility: hidden`, as the eye's off-screen windows
  do (`--wof`); also when the eye is behind P's plane. A corner not beyond Q's plane counts as seen. A first version
  tested bounding spheres against a cone: B's ellipse is 50 wide and A was seen edge-on, so it kept A's nested window
  at the corner. `experiments/nestcheck.js` compares the pages with and without it (`NOF=0`), pixel for pixel, from
  42 views over four portal pairs (facing walls: the corridor, floor and ceiling, wall and floor, the corner).
- Measured at the corner, where it culls every nested window (`portalcost.js`, 5 rounds, load ~5): strafing 26 fps
  with and without it, draw 20.2 against 18.7 ms a frame, style 6.67 against 6.74 ms a pass; idle style 1.12 against
  1.42. And strafing flips A's nested window between culled and not (the test is conservative near the edge), and
  each flip re-rasters its copy: raster 75 → ~260 ms a second. So it's opt-in, `NOF=1`; the default build is
  byte-identical to main's.

## The rover's share

Strafing at the corner (5 rounds, load ~4): today 27 fps; the copies' rover without treads, eyes, antenna and RTG
(`experiments/rovlo.css`, what the `low` preset and the `.lo` copies draw) 33; no rover in the copies 34; the old drone
(`ROVER=0`) 35; no windows 45. Its detail is a third of what the portal views cost here.

**Done (2026-12-16): the rover painted, not modelled.** ~86 faces → 38 (`src/rover.py`'s docstring): each wheel is a
disc spun by the `rotate` property (no spinner group, so no render surface) and one still tread quad, instead of a
six-flat tread prism, two discs and a spinner; the RTG is painted on the chassis's back, the eyes in the visor, the
antenna is one face; every preset with windows draws all of it (min has none, so no rover). At the corner (`portalcost.js`, 5 rounds, interleaved, unleased,
load ~5), main → painted: strafing 22 → 29 fps, idle 42 → 46, turning 25 → 30; draw per frame 20.6 → 18.9 ms
strafing; style per pass unchanged (7.2 vs 7.3 ms).

Render the scene once to a texture instead of copying it? Not possible, and not cheaper where a reuse would do:
`RENDER_TO_TEXTURE.md`.

## Next, by size of the gain

1. ~~The rover in copies~~ (done, above). Left: its detail drawn only while it's large in the window.
2. A copy's contents culled to what its window can see: bodies by a test on their wrapper, static faces by flags per
   (portal cell, eye direction) as face culling does per floor cell. Largest when the portal is small on screen.
3. The world-space copy, if a GPU measurement shows it cheaper there, for portals on the room's surfaces. The pages in
   `out/pc/` (built by hand from `out/riftlab.html` with the corner's start values and these CSS files) compare
   today, world-space, a light rover and no windows on a machine with a GPU; world-space's holes are placed for the
   corner's portals only (shoot them elsewhere and it draws wrong).
