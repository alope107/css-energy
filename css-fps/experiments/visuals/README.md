# Visuals experiments: what fits the engine

Branch `fps-visuals`. `PROPS=<names>|all` builds the lab with decorative props (`src/props.py`, `src/mesh.py`,
`src/robot.py`); without `PROPS` the page is byte-identical to main's (checked: only the build stamp differs).
`make out/props.html` builds `PROPS=all`. Props are drawn only: no physics, no portals' knowledge of them.

Measured 2026-12-14 on a 2-core sandbox, headless Chrome 158, interleaved, unleased. Two compositing paths:
software (the harness default, `--disable-gpu`-like: what `make smoke` sees) and GPU compositing on SwiftShader
(`GPU=1`, SkiaRenderer; **`SWS=1`'s old flags silently draw with SoftwareRenderer on Chrome 158**, check a trace for
`SkiaRenderer::BeginDrawingFrame`). Neither is a real GPU: SwiftShader still fills pixels on the CPU. Not measured on
real hardware.

## What the engine charges for

1. **Every 3D-transformed element is a cc layer, and every layer costs every frame the camera moves**: draw
   properties, commit, the 3D sort, the draw. ~4 µs of compositor CPU per layer per frame on the GPU path; in software
   the draw is per quad and saturated already. Static faces cost no *style* (they never restyle) but they are not
   free. A face has no cheaper form: anything non-coplanar is its own layer.
2. **Portal copies multiply layers.** A prop in `ROOM_HTML`'s company is in every visible scene copy: 330 mesh faces
   became +1,460 cc layers at the start view (335 → 1,795), 0.5× walking throughput.
3. **cc's 3D sort is a BSP tree built in paint order.** The first polygon is the root; each splits every *later*
   polygon that straddles its **infinite** plane, whether or not they touch. Consequences:
   - Paint props **after** the room, bodies and portals (gen.py now does: `PROPSFIRST=1` to compare). Props first:
     5–9 fps with everything on; last: 23–30.
   - **Big mid-air planes are poison**, painted early or late: 8 stacked hologram slices drew ~210 extra quads a
     frame (24 fps vs 37); 3 rotating 340-px dust sheets ~150. Cost grows with the number of other planes in the scene.
   - Small planes, planes flush with a room surface (decals, monitors, wall units) and convex closed meshes (a box
     never splits itself) are cheap.
4. **Raster** happens when a painted layer's scale on screen changes (every frame of a walk). A **solid-colour**
   layer never rasters (cc draws a solid quad): see the homography trick below.
5. **Style**: anything reading the eye restyles every frame it moves (~40 µs an element, like a sphere's disc). A
   compositor animation (`transform`/`opacity` keyframes on an element whose parent chain doesn't restyle) costs no
   style, but forces a frame each vsync while it runs.

## Techniques, verdicts

| technique | verdict | cost and why |
|---|---|---|
| **Solid-colour meshes via homography** (`mesh.py`) | fits, layer-bound | A `matrix3d` with a perspective row maps a solid square onto any convex quad; a triangle is a quad with a sub-pixel bulge. 0 raster ever. 800-face knot: 14.5 ms/frame vs 51 for classic border triangles (2× the layers, raster, visible diagonal seams). Budget faces like layers. |
| **LOD + frustum culling + auto-impostors** (`props.py` Lod) | fits: the key enabler | One wrapper per prop restyles per frame (distance, yaw/pitch frustum), shows the mesh near and in view, an 8-direction impostor far, nothing off screen (`display:none`: no layers). Impostor atlases are the mesh rendered by Chrome itself (`impostor.sh`). Portal copies get impostors only. All props: 29 → 53 (GPU path), 53 → 61 (software) units walked per second. |
| **Directional sprites** (Doom-style) | fits | One billboard, row from `atan2(eye − pos) − facing` in eighths, walk frame from a stepped animation. The patrol is a compositor `translate` on the wrapper; only the billboard restyles (it recomputes the same place from its own patrol parameter). Atlas = the 3D robot rendered by Chrome (`atlas.py/.js`). |
| **Live jointed 3D model** (`robot.py`) | fits near only | Joints are nested groups with compositor keyframes: 0 style. ~96 layers: LOD'd to its own sprite beyond 420 px, and the copies show the sprite on the same timeline. |
| `<video autoplay muted loop>` as a face | **best animated texture** | 0 raster, 0 main thread, decoded off-thread, 98 KB for 4 s. Pauses in culled windows. Each copy is its own element (and data URI). |
| opacity flipbook (stacked frames, `steps(1)`) | fits | 0 raster, 0 style; N layers, only 1 drawn. Good for short loops. |
| compositor scroll in an `overflow:hidden` face | fits | 0 raster, but continuous: a frame every vsync. |
| animated WebP | fits, too big | cc animates it (no main thread), but 1.35 MB vs 98 KB of VP9 for the same clip. |
| `background-position` animation | **avoid** | style + paint + raster every frame (55 ms/s raster for 3 screens at idle). |
| **Cutouts** (alpha planes) | **best detail per layer** | Railing, fan grille, foliage, decals: one layer however intricate. Real parallax for free: a grille in front of turning blades. Keep them small or flush. |
| fake cloth (hinged strips) | fits | 10 nested strips, each swaying on the compositor with a phase lag: a travelling wave, 0 style. |
| volumetric slices (hologram) | **avoid live; bake** | BSP bomb (above). Baked into a 16-turn sprite atlas from the slice stack itself: +24 quads, no frame loss. |
| particles | tiny layers fit; sheets don't | 16 three-pixel motes on compositor loops; big particle sheets get shredded by the sort. |
| cross-plane impostors (plant foliage) | ok far, careful near | crossed planes split each other (and are mid-air planes); the plant is LOD'd to an impostor. |

## The full set, against the bare lab (`out/all.html` vs `out/riftlab.html`)

All 12 props (`ALL` in props.py): reactor (lathe mesh + spinning core), ceiling fan, sprite crowd, patrol robot,
railing, potted plant, decals, wall fan, banner, hologram (baked), dust, five monitors (one per texture technique).

- Style per walking pass: **1.12×** (IQR 1.12–1.18; `tools/walkcost.js` via `ab.js`, 4 rounds). First attempt: 1.61–1.68×.
- Walking throughput (`experiments/walkab.js`, 6 rounds): software 64 vs 117 (0.55×); GPU path 53 vs 65–107 (0.5–0.8×,
  noisy). First attempt with the cutout set alone: 0.57× in both; with everything and no LOD: 53 / 29.
- cc layers at the start view: 478 (bare 335; first attempt with fewer props: 1,181).
- `make smoke` on this sandbox: 14/18 on both pages, the same 4 failing on main's page with the same numbers (walk,
  look, through, reset: physics at 64–93% of real time here). `tools/quality.js`: 10/10.

## Gotchas found on the way

- Engine names: `--sx` (the pointer, inherited) and `--ln` are the engine's: re-registering them as non-inherited
  would have broken aiming. Classes `.b<i>` and `.f<k>` are bodies' and faces'. Prop names are prefixed (`--sp*`, `--l*`).
- A rule keyed by a type (`.props i`) is tried on every `<i>` restyled, the engine's register cells included: every
  prop element has a class (`.pf`, `.pg`) and rules key on it.
- `opacity` on a `preserve-3d` group flattens it: animate opacity on leaves only.
- Props are not colliders: a portal can open on the wall behind the wall fan.

## Commands

    PROPS=all PLAIN=1 python3 src/build.py out/all.html     # or make out/props.html
    LODOFF=1 ...                                            # every Lod's mesh, never culled (to compare)
    PROPSFIRST=1 ...                                        # props painted before the bodies (to compare)
    node experiments/visuals/shots.js page name:x,z,yaw ... # screenshots, cursor parked in the dead zone (out/vis/)
    node experiments/visuals/quads.js page                  # quads drawn per frame walking; XCSS='…' ablates; GPU=1
    node experiments/visuals/texcost.js page                # facing the monitor wall: idle and strafing costs
    node experiments/walkab.js n a.html b.html              # throughput, interleaved; GPU=1, W/H viewport
    python3 textures/props/make.py                          # the cutout and decal images
    experiments/visuals/impostor.sh reactor plant           # impostor atlases (Chrome renders the meshes)
    python3 experiments/visuals/atlas.py ... ; node experiments/visuals/atlas.js ...      # the robot's sprite atlas
    python3 experiments/visuals/holoatlas.py ... ; node experiments/visuals/atlas.js ...  # the baked hologram
    textures/props/r110.sh                                  # the monitors' Rule 110 (ffmpeg cellauto)

## Next, if any of this goes in

- Real-GPU numbers (none here): the per-layer CPU cost should dominate, fill should vanish.
- A level format entry for props (`levels/*.json`), and portal shots refused on surfaces a prop covers.
- Impostors for wall-mounted props should be flat front views, not billboards.
- The video's data URI is repeated in each scene copy's HTML (page 6 MB); serve it beside the page in `dist`.
