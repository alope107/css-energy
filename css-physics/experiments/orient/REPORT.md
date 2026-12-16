# Orientation encodings: angles instead of quaternions (2026-12-16)

Question: can the registers hold angles instead of the quaternion, with fewer registers, and what does it do to speed
and stability? Built behind `ORIENT=quat|euler|rotvec|mrp` (`src/orient.py`; default `quat`, byte-identical to main
apart from the hypot fix below). css-physics only (css-fps untouched).

| `ORIENT` | registers hold | #LS rebuilds | LF writes | render (.bd) |
|---|---|---|---|---|
| `quat` (main) | qx qy qz | qw = sqrt(1 − v²) | normalized v, qw ≥ 0 | sqrt + 9 entries |
| `euler` | a b c, R = Rz(c) Ry(b) Rx(a) | 4 components from 6 half-angle sin/cos | 3 atan2, scale-free | 6 sin/cos + 9 entries |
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

## Verdict

- Fewer registers: no (3 either way).
- Stability: any of the three fixes the quaternion's real weakness, boxes resting upside down (qw ≈ 0) that jitter and
  never sleep. MRP is the cleanest (no trig, best conditioned, ‖p‖ ≤ 1 fits the old register range).
- Cost: +4–9% per pass at 32 bodies, +10% (mrp) to +18% (euler) when most bodies sleep, from rebuilding the
  quaternion on #LS for every body.
- Lever not built: rebuild it only where it's read (awake, neighbour, pressed). Blocked by predict_orientation: its
  L0 branch for not-simulated bodies reads the quaternion for every body (neighbour matrices on L1), and `nb` is only
  known at L0. Restructuring it (solver code css-fps shares) would make the extra cost scale with awake bodies.
- A cheaper fix for the quaternion alone: keep qx qy qz but read them back as exact `<integer>`s (reg-explore: an
  animated registered integer crosses var() with every digit). That leaves only the timeline's 1.25e-7, so qw's error
  near 0 drops from ~1e-3 to ~5e-4: better, but not MRP's 1e-6. Untested.

## Found on the way: box/sphere distance always 0 on main (fixed, branch physics-hypot-fix)

`--p<box>_<sph>di` was declared as a bare `hypot()`, which gen3d.py's Firefox rewrite turns into `1 * hypot(…)`:
invalid for a registered `<number>` without calc(), so it was 0. Every near box/sphere pair took the "centre inside"
branch: spheres collided with square-cornered boxes grown by r. A ball rolled into a box corner rests touching it
with the fix (27.8 from the corner, r 28) and was deflected sideways to 85 away on main. Since aa84d17 (2026-12-05).

## Files

- `src/orient.py`: the encodings (Python start states, cssgraph #LS/LF expressions, render CSS); hooks in gen3d.py,
  build3d.py, solver/flags.py (`read_back(quat=)`), solver/state.py (`M.rawq`).
- `scenes.py` → `scenes.json` (BODIES_JSON); `settle.js` (settle time, wakes, travel before sleep); `freeze.js` (one
  state frozen into every encoding); `precision.py` (the register round-trip model behind the accuracy table).
- Build: `BODIES_JSON=experiments/orient/scenes.json SCENE=flip SCENE_LIST=flip COUNTS=8 PLAIN=1 ORIENT=mrp python3
  src/build3d.py out/orient/mrp-flip.html`; run `node experiments/orient/settle.js out/orient/mrp-flip.html`.
