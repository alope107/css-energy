# Portals as a texture instead of a copy? (2026-12-16)

Question: instead of a copy of the room in each portal window, render the scene once into a texture and put that on
the portal (an SVG filter, `element()`, …)?

Short answer: no, for two reasons. **No CSS feature draws an element a second time from another camera.** Every
render-to-texture route reuses pixels some render already drew from its own camera, and the view through a portal
needs another camera. And **where a reuse would do, it costs more than a copy in software compositing**: filters cost
per pixel, a copy costs per layer, and a copy's layers are cheaper than a window's pixels.

The window already is render-to-texture. `.win` (`overflow: hidden` + `perspective`) is a render surface: Chrome
draws the copy into an offscreen texture and draws that texture clipped to the ellipse. The DOM copy plays the part
of the second batch of draw calls a GPU engine issues for a portal. Games pay for that second draw too. CSS has no way
to replay one subtree's draw calls under another transform, so the copy is that replay.

## Survey: what can show an element's picture elsewhere, no script

`experiments/rtt/survey.html`, one 3D cube per case (`node experiments/rtt/shot.js survey.html out.png [firefox] [gpu]`).

| # | Route | Chrome 153 / 161 | Firefox 157 |
|---|---|---|---|
| 2 | `filter: url()` with feOffset + feMerge: the element's picture twice | yes | yes |
| 3 | feImage of an SVG element in the page (a displacement map styled by CSS) | no | no |
| 4 | feImage of an HTML element | no | no |
| 5 | `-webkit-box-reflect` | yes (mirror + offset only) | no |
| 6 | `backdrop-filter: url()`: SVG filters over the pixels already drawn behind the element | **yes** (reads only within its own box; mirrored at the edge) | no |
| 7 | `<use>` of a foreignObject | no | yes |
| 8 | SVG image (`<img>`) with 3D HTML in a foreignObject | draws, **no depth sort** (bug, `bugs/chrome-svg-image-preserve3d-order.html`), static: a separate document, no access to the page's state | yes |
| 9 | `element()` / `-moz-element()` | no | yes |
| – | `::view-transition-new()` (a live picture of an element, 3D-transformable) | needs script or a navigation (the page's state is lost) | – |

Blink never sets cc's `cache_render_surface`, so no render surface is kept between frames: a "texture" that a copy
draws into is redrawn every frame anyway. There is no temporal reuse either (an impostor refreshed every N frames).

## Cost: reusing pixels against a copy

`experiments/rtt/reusecost.js`: a synthetic room of ~126 layers turning under an animation, 1280×720, a second
picture made each way. 4 interleaved rounds, unleased, load ~1.5.

| variant | software: fps | software: draw ms/frame | SwiftShader: fps |
|---|---|---|---|
| scene alone | 54.4 | 6.1 | 53.8 |
| + window with a DOM copy (another camera) | 54.0 | 9.2 (+3.1) | 53.0 |
| + `backdrop-filter` feOffset, 420×560 ellipse | 54.3 | 10.6 (+4.5) | 49.1 |
| + `backdrop-filter` feDisplacementMap (a zoom) | 53.9 | 13.7 (+7.6) | 41.6 |
| + `-webkit-box-reflect` (half the screen) | 54.2 | 14.3 (+8.2) | 52.7 |
| + `filter` feOffset + feMerge (full screen) | 44.5 | 19.4 (+13.3) | 37.2 |

The copy: ~25 µs per layer, as PORTAL_COST.md found (~30). The filters: ~20 ns per pixel and up. On SwiftShader the
filters cost frames too, but there pixels are filled on the CPU; a real GPU runs filters as cheap shader passes, and
it can't be measured here.

## What's left

- **Approximations, not exact views.** With `backdrop-filter: url()` a nested window could show the outer window's
  own picture zoomed about its centre: a static zoom filter, its centre and scale following the element's transform,
  since the filter applies in the element's space. That's the trick games use for the deepest level of recursion,
  instead of the flat discs at `REC`. It's wrong wherever parallax shows. In software it costs per pixel, more than
  the nested copies it replaces, which are cheap when clipped (PORTAL_COST.md). Not built.
- Not even mirrors: `-webkit-box-reflect` flips the picture in the screen's plane, while a mirror reflects the world
  in its own plane (another camera again).
- The per-layer cost stays the lever: fewer layers in the copies (PORTAL_COST.md's "Next").
