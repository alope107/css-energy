# Orientation encodings: angles instead of quaternions (2026-12-16)

Question: can the registers hold angles instead of the quaternion, with fewer registers, and what does it do to speed
and stability? Built behind `ORIENT=quat|euler|rotvec|mrp` (`src/solver/orient.py`, default `quat`), for css-physics
and, since round 2, css-fps.

**Round 2 (the solver change, below): the quaternion is rebuilt only where it's read, so every encoding now costs
what quat does (within 1–4%), quat itself got a little cheaper, and css-fps builds with any encoding.** Round 1's cost
numbers (+4–9%, +10–18% sparse) are for the rebuild on #LS, which is gone.

| `ORIENT` | registers hold | rebuilt (round 1: on #LS) | LF writes | render (.bd) |
|---|---|---|---|---|
| `quat` (main) | qx qy qz | qw = sqrt(1 − v²) | normalized v, qw ≥ 0 | sqrt + 9 entries |
| `euler` | a b c, R = Rz(c) Ry(b) Rx(a) | 4 components from 6 half-angle sin/cos | 3 atan2 (round 2: a, c = s ∓ d, below), scale-free | 6 sin/cos + 9 entries |
| `rotvec` | θ·axis, ‖r‖ ≤ π | hypot, sin, cos | 2 atan2(‖v‖, ‖w‖)/‖v‖ | hypot, sin, cos + 9 |
| `mrp` | v / (1 + w) = tan(θ/4)·axis, ‖p‖ ≤ 1 | 1 / (1 + p²), no trig | v / (‖q‖ + ‖w‖) | 1 division + 9 |

The solver is unchanged: it still integrates and solves with quaternions, so Euler's gimbal lock never enters the
kinematics (only the conversion), and the conversions need no normalized copy (every form above is scale-invariant).

## Registers: no saving

The quaternion already costs 3 registers: qw is derived (ARCHITECTURE.md "Registers"). A general orientation needs 3
numbers, so every encoding is 3, and per body stays 12 + the sleep counter. Packing two angles into one register
would leave about 10 bits each (var()'s 6 significant digits bind first), 0.35°, far too coarse for state;
reg-explore found packing saves 10–25% at best.

## Accuracy: where the quaternion loses

The register round trip (1/16 px timeline steps, then var()'s 6 significant digits), as the rotation error it adds
(`precision.py` model, median / max over each set, radians):

| set | quat | euler | rotvec | mrp |
|---|---|---|---|---|
| random | 1.4e-6 / **1.6e-3** | 3.1e-6 / 1.0e-5 | 2.9e-6 / 8.1e-6 | 1.2e-6 / 3.2e-6 |
| near 180° | 9.4e-5 / **2.0e-3** | 3.5e-6 / 1.0e-5 | 3.2e-6 / 8.0e-6 | 9.4e-7 / 1.7e-6 |
| Euler gimbal (yaw ≈ 90°) | 1.4e-6 / 8.8e-4 | 4.0e-6 / 1.1e-5 | 3.3e-6 / 8.3e-6 | 1.3e-6 / 2.9e-6 |

qw = sqrt(1 − |v|²) is ill-conditioned where qw ≈ 0: a rounding of 5e-7 in |v| becomes ~1e-3 in qw. The error is a
rotation about the vector part's axis. **Every upside-down resting box has qw = 0 exactly** (a flip about a horizontal
axis, any yaw, is a 180° turn about a horizontal axis), so its error is a tilt: the box rocks on its contacts.
Euler's singularity costs nothing here: the matrix is continuous in the angles and atan2 recovers a valid triple.

## Stability (live, Chromium, physics time)

`settle.js` on 8-body pages (the 4 hand-made boxes + 4 spheres, `scenes.py`): stress stacks (`yaw180`: yawed ~180°,
qw ≈ 0 about a vertical axis; `flip`: upside down, qw ≈ 0 about a horizontal one; `yaw90`: Euler's gimbal lock) and 12
seeded random drops. Time until every body sleeps (cap 25 s), all 60 runs repeated after the hypot fix:

| | quat | euler | rotvec | mrp |
|---|---|---|---|---|
| yaw180 | 11.1 s | 12.8 s | 12.6 s | 12.5 s |
| **flip** | **never** (3 boxes) | 18.2 s | 18.1 s | 18.5 s |
| yaw90 | 7.2 s | 7.1 s | 7.1 s | 7.3 s |
| random drops: never sleep | **1 / 12** (r1) | 0 / 12 | 0 / 12 | 0 / 12 |
| random drops: mean (never = 25 s) | 4.79 s | 2.79 s | 2.79 s | 2.79 s |

The failures repeated in a second run (before the hypot fix: quat failed flip and r1 again). quat's awake boxes in
`flip` had qw 0.002–0.019 and jittered at 27–490 mrad/s, 2–5 px/s, sleep counters never above 2; the same poses
under mrp slept (counter 45–46). r1's never-sleeping box: qw 0.0004, creeping 2 px/s. The three other encodings
settle alike (their trajectories nearly coincide). All four pass `smoke.sh 16` in Chromium (every check, 25/25 touch).

## Speed (mini PC, interleaved with ab.js, unleased; other sessions' jobs ran alongside)

Live pages diverge (each encoding rounds differently, so the tower falls differently): their bigmed compares different
piles. The fair numbers come from one state frozen into every encoding (`freeze.js`: the quat page's registers at
1.2 s / 2.5 s, converted; the next velocities agree to 3 decimals in all four):

| 32 bodies, frozen, ratio to quat (median, IQR) | f12 (17 awake) | f25 (13 awake) |
|---|---|---|
| quat vs itself | 1.005 (0.97–1.05) | 0.990 (0.98–1.02) |
| euler | 1.033 (0.96–1.09) | 1.057 (1.02–1.09) |
| euler, named half-angles (`ORIENT_LET=1`) | 1.068 (1.02–1.12) | 1.064 (0.99–1.13) |
| rotvec | 1.037 (1.01–1.13) | 1.061 (0.99–1.09) |
| mrp | 1.085 (0.99–1.15) | 1.088 (1.07–1.10) |

Frozen pages strip the pose animations, so these are the engine alone; the render's extra helpers (4–6 declarations
per moving body, two passes a frame) come on top. Live 32-body tower (diverging, so rough): 1.06–1.13. 16 bodies live:
within noise (0.99–1.07).

**Where it goes:** quat's frozen page plus 96 dummy registered declarations on #LS (3 per body, MRP's form) costs
1.053, MRP 1.061 (quat vs itself 1.014). MRP's whole extra cost is the 3 extra declarations per body on #LS (~10 µs each
a pass), recomputed for every body, asleep or not; the trig barely matters (MRP has none and costs as much as Euler).
Cutting the encoded registers' inheritance below #LS (pinned on #LT) changed nothing (1.072).

Sparse regime (field of 32, one dragged, `sparse.js`, 3 alternating rounds): median pass quat 8.53 ms, mrp 9.42 ms
(+10%), euler 10.03 ms (+18%: its 24 inlined trig calls per body on #LS); drag 37–38 / 35 / 33–35 fps.

## Round 1 verdict

- Fewer registers: no (3 either way).
- Stability: any of the three fixes the quaternion's real weakness, boxes resting upside down (qw ≈ 0) that jitter and
  never sleep. MRP is the cleanest (no trig, best conditioned, ‖p‖ ≤ 1 fits the old register range).
- Cost: +4–9% per pass at 32 bodies, +10% (mrp) to +18% (euler) when most bodies sleep, from rebuilding the
  quaternion on #LS for every body.
- Lever not built (round 2 built it): rebuild it only where it's read (awake, neighbour, pressed). Blocked by
  predict_orientation: its L0 branch for not-simulated bodies reads the quaternion for every body (neighbour matrices
  on L1), and `nb` is only known at L0. Restructuring it (solver code css-fps shares) would make the extra cost scale
  with awake bodies.
- A cheaper fix for the quaternion alone: keep qx qy qz but read them back as exact `<integer>`s (reg-explore: an
  animated registered integer crosses var() with every digit). That leaves only the timeline's 1.25e-7, so qw's error
  near 0 drops from ~1e-3 to ~5e-4: better, but not MRP's 1e-6. Untested.

## Found on the way: box/sphere distance always 0 on main (fixed, branch physics-hypot-fix)

`--p<box>_<sph>di` was declared as a bare `hypot()`, which gen3d.py's Firefox rewrite turns into `1 * hypot(…)`:
invalid for a registered `<number>` without calc(), so it was 0. Every near box/sphere pair took the "centre inside"
branch: spheres collided with square-cornered boxes grown by r. A ball rolled into a box corner rests touching it
with the fix (27.8 from the corner, r 28) and was deflected sideways to 85 away on main. Since aa84d17 (2026-12-05).

## Round 2: the quaternion rebuilt where it's read (the solver change)

Nothing per body on #LS any more, in any encoding (quat's `QW<i>` went too): `orient.quat_lets` declares the
quaternion under the gate of each reader, `orient.register_quat` inlines it for the rare ones:

| reader | where, gated on |
|---|---|
| the predicted orientation (`state.predict_orientation`) | L0, `ac<i>` (simulated) |
| an asleep neighbour's matrix for the broadphase | L1, `nb<i>` (it no longer goes through L0's not-simulated branch, which is gone) |
| a sphere's final turn (`state.final_state`) | LFIN, `ac<i>` |
| the pick ray (`ray.py`), the held body (gen3d.py) | the pick pass; `GIr = i + 1` |

LF writes the encoding (`orient.from_quat`, in `final_state` now); css-fps's portal crossing writes the turned
quaternion through it too. The render's `.bd` matrix is patched per encoding in `rigid3d.expand_css` (both projects).
`make test` has `test_orient.py`: every encoding rebuilds what it stored and `from_quat` gives the same rotation for
q and −3q, on cssgraph's evaluator.

**Euler's gimbal lock, found by that test:** the matrix form `a = atan2(m21, m22)` is atan2(0, 0) at b = ±π/2 (a yaw
of 90° with any roll) and loses the roll. With half angles, `z + x = (cos β − sin β) sin(γ + α)`, `w − y = (…) cos(γ +
α)`, `z − x = (cos β + sin β) sin(γ − α)`, `w + y = (…) cos(γ − α)`: `a, c = s ∓ d` with `s = atan2(z + x, w − y)`,
`d = atan2(z − x, w + y)` stays defined there (one of the two is 0/0 at the lock, where only the other matters). a
and c land in (−2π, 2π]; their registers' range is ±6.3.

**Cost (interleaved with `ab.js`, unleased, other sessions' work alongside; ratio to the new quat, median (IQR)):**

| | euler | rotvec | mrp | quat before (round 1's solver) |
|---|---|---|---|---|
| css-physics 32, one state frozen into each (`freeze.js`, 16 awake; 12 rounds; quat vs a copy of itself 1.008 (0.98–1.06)) | 1.017 (0.94–1.10) | 0.991 (0.89–1.03) | 1.019 (0.95–1.10) | 0.979 (0.93–1.03) |
| css-physics sparse (field of 32, one dragged, `sparse.js` drag median; 10 rounds; quat 6.21 ms) | 1.038 (1.00–1.04) | 1.038 (1.01–1.05) | 1.022 (0.97–1.05) | **1.043 (1.03–1.05)** |
| css-fps walking (`walkcost.js`, 10 rounds; quat 3.72 ms) | 1.009 (1.00–1.03) | 1.005 (1.00–1.01) | 1.007 (0.98–1.01) | 1.011 (1.00–1.02) |
| css-fps all bodies moving (`movecost.js`, 10 rounds; quat 22.1 ms) | 1.009 (0.99–1.03) | 1.012 (0.98–1.02) | 1.008 (0.99–1.03) | 1.013 (1.01–1.04) |

The frozen page wobbles every register, so its spread hides a few percent; the sparse case is the one that resolves
them: the gate saves quat 4% there (QW off #LS), and the angle encodings pay 2–4% over that new quat, under the old.
css-fps's "before" is round 1's build, which still had the spin bug below.

**Stability, css-physics** (`settle.js`, 8 bodies, same scenes as round 1, cap 25 s):

| | quat | euler | rotvec | mrp |
|---|---|---|---|---|
| yaw180 | **never** (3 boxes, 6 wakes) | 12.0 s | 12.1 s | 12.0 s |
| **flip** | **never** (3 boxes) | 14.1 s | 15.4 s | 17.9 s |
| yaw90 | 7.1 s | 7.4 s | 7.2 s | 7.3 s |
| random drops: never sleep | **1 / 12** (r1 again) | 0 / 12 | 0 / 12 | 0 / 12 |
| random drops: mean (never = 25 s) / median | 4.79 / 2.29 s | 2.74 / 2.12 s | 2.79 / 2.08 s | 2.90 / 2.14 s |

(yaw180 settled under quat in round 1: qw ≈ 0 about a vertical axis is an error in yaw, mostly harmless, and whether a
box settles there is luck.)

**css-fps** (`../css-fps/experiments/orient/`: `flipped.css`, the lab with its three cubes and the brick upside down,
a hair off; `settle.js`, two runs each): every body asleep at 14.8 / 15.4 s under quat (2–3 wakes), 0.5 s under
euler, rotvec and mrp (the minimum: 45 still passes). All four encodings pass `make smoke` (18/18), `plats.js` 16/16;
quat passes `show-check` 14/14 and `playtest.js` 14/14. css-physics: `smoke.sh 16` passes in Chromium for all four,
in Firefox and WebKit (NOIF) for quat and mrp.

### Found on the way: css-fps boxes 1–3 never kept an orientation (fixed here and on branch css-fps-spin-fix)

The portal windows' corner values were named `--q0x` … `--q3z` (registered not inherited, a57c775, 2026-11-29): the
same names as bodies 0–3's predicted quaternion, registered inherited. The later `@property` wins, so the solver's
final state read the predicted quaternion's x, y, z as 0 on bodies 1–3 (the lab's three cubes): their orientation
went back to upright on every step, turned only by that step's contacts. A cube spinning at 3 rad/s in free fall
didn't turn at all; one started upside down or tilted came back upright on its first step. Cubes look alike every 90°,
which hid it; the brick (body 4) was fine. Renamed `--wq…`; gen.py now fails the build when a property is registered
twice differently.

## Files

- `src/solver/orient.py`: the encodings (Python start states and field lists, cssgraph rebuild and LF expressions,
  render CSS); used by solver/state.py, rigid3d.py (pose fields, `.bd`), gen3d.py, build3d.py, and
  css-fps's gen.py, build.py, editor/gen.py; `tools/lib/physics.js` and css-fps's `tools/lib.js` (`openAt`) read and
  write any encoding.
- `scenes.py` → `scenes.json` (BODIES_JSON); `settle.js` (settle time, wakes, travel before sleep); `freeze.js` (one
  state frozen into every encoding); `precision.py` (the register round-trip model behind the accuracy table).
- `compare.sh`: every encoding side by side, css-physics and css-fps, with an index (`out/compare/index.html`).
- Build: `BODIES_JSON=experiments/orient/scenes.json SCENE=flip SCENE_LIST=flip COUNTS=8 PLAIN=1 ORIENT=mrp python3
  src/build3d.py out/orient/mrp-flip.html`; run `node experiments/orient/settle.js out/orient/mrp-flip.html`.
