# Visuals experiments: what fits the engine

Branch `fps-visuals`. `PROPS=<names>|all` builds the lab with decorative props (`src/props.py`, `src/mesh.py`,
`src/robot.py`); without `PROPS` the page is byte-identical to main's (checked: only the build stamp differs).
`make out/props.html` builds `PROPS=all`.

**The set `all` builds** (2026-12-15, the user's picks): sprites, the patrol robot, the railing, decals, the baked
hologram and two monitors, the two nearest the start (z 210, 390), both the compositor-scrolled strip (`MONS`). The
reactor, both fans, the plant, the banner and the dust are out of it but still build by name (`PROPS=plant,…`);
`PROPS=all0` is the first set, the one the numbers below were taken with.

**What props block** (`props.physics()`, read by gen.py before the solver is built; without `PROPS` nothing changes):
- the railing is a collider: a hidden block on the ledge's front edge (12 thick, 48 tall), a platform to the solver
  (bodies and the player stop at it; a rift shot at it is blocked) that nothing draws, bakes or shades by
  (`level.drawn()` skips `hidden`; gen.py passes bake.py, the cull and BODYINFO only the level's own blocks). It costs
  every body a third platform slot (a point within reach of the block's top, the ledge and the railing exists for
  every body's margin).
- the monitors are a cover on the +x wall: a footprint in the rift gun's OBST list, so a portal shot there slides to
  the nearest free edge, or is blocked if that edge is off the wall.
- the hologram's block top takes no portals (the projector is at its centre; any portal on that top overlaps it).
- decals (paint flush with a surface) and the moving robots don't block portals.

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
- Props were drawn only at first: a portal could open on the wall behind the wall fan. Now `props.physics()` says
  what each blocks (above).
- Billboards in a scene copy need the copy's eye (`--vex…`, set on `.vc`) passed down by every wrapper: the baked
  hologram in a plain `.pg` faced a fixed direction through the portals (now its copies sit in a `.lod`, `full_eye`),
  and the robot's far sprite, in a LodWorld's shift wrapper, faced the origin (`.lod>.lf>.pg` passes it on).
- A billboard turned about y alone is edge-on from straight above or below: through a floor or ceiling portal the
  robots were slivers. They now tilt about their feet towards the eye's elevation too, up to 72° (`SPR_TILT`; any more
  and a sprite lies in the floor), the row still from the horizontal angle. `--spb` on `.sprites` is the floor's
  height under them (the ledge robot's copies).
- The baked hologram can't be a billboard from above: tilted, it showed its side view lying off the projector, and
  straight above its turn to the eye (atan2 of two near-zero offsets) spun. Its slices are horizontal, so from above
  it is a ring: `holotop.py` renders that top view (Chrome, from the slice stack) onto one horizontal plane at the
  stack's centre, turning with it on the compositor; between 40° and 60° of elevation (`--hoa`, `--hte`) the
  billboard fades out and the plane in (the flicker moved from opacity to `filter: brightness`, so opacity is free
  for the fade).
- The robots' walk (2026-12-16), built from the feet (`robot.gait`, `robot.pose`): footfalls `STRIDE` apart, a planted
  foot never moves; the hips vault over it on a near-straight leg (highest over the foot, slower there: `VAULT`);
  two-link IK solves each thigh and knee to reach its ankle, and ankle joints keep the feet flat (a foot that was part
  of the shin rocked on its corners as the leg turned, its toe and heel sliding); a lifted foot eases between
  footfalls, `LIFT` high. Forward kinematics on the solved angles puts the planted foot on its spot, flat, at every
  phase (0.0 px). First the knee bent on the backward sweep (a moonwalk), then the body slid at `SPEED` under
  swinging legs.
- A sprite holds each walk frame for 1/`FRAMES` of the cycle: moving on smoothly meanwhile, the frame's planted foot
  slid forward until the next frame snapped it back (the feet glided). The patrol wrappers now move in steps, one per
  frame, each frame drawn where its legs put the body. The billboard places itself (its transform from the stepped
  patrol parameter, `steps(2n)` on `sppt`, the walk on the same delay): placed by a compositor animation of its
  wrapper, the step landed a frame or two before the main thread's new walk frame under load, and the feet jittered.
  Only the soft shadow still rides a compositor wrapper (smoothly). And
  patrols are whole strides long (`snap`), so a robot turns with both feet down; the live robot's path is a whole
  number of cycles for the same reason. The atlas has 16 frames (`atlas.py out/atlas.html 128 8 16`, `atlas.js
  out/atlas.html out/robot.png 2048 1024`, saved as WebP quality 90 with Pillow): its planted foot keeps its width and
  moves back 5.5-5.8 atlas px a frame, the step's 4.39 world px.
- A window culled at load (`content-visibility: hidden`) started its copies' animations when it first showed: the
  robots seen through it walked out of step with the real ones. Each eye window is now held visible for the page's
  first 0.15 s (`--pboot`, animated on its `.pt`: `.win` has the opening animation), so every copy starts with the
  page; culled later, a copy keeps its start times.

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
- A level format entry for props (`levels/*.json`).
- Impostors for wall-mounted props should be flat front views, not billboards.
- The video's data URI is repeated in each scene copy's HTML (page 6 MB); serve it beside the page in `dist`.
