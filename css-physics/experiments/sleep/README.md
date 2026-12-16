# Sleep knobs (2026-12-16)

Can bodies sleep more aggressively, and with what knobs? Three environment variables, read by both generators
(`rigid3d.sleep_params`; css-physics `docs/ARCHITECTURE.md` "Sleeping and waking"):

| Knob | Default | A pass is still when… |
|---|---|---|
| `SLEEP_DX` | 0.03 px/step (2.7 px/s) | the body moved less than this (or just undid the last step's move) |
| `SLEEP_DA` | 0.0008 rad/step (0.072 rad/s) | and turned less than this (likewise) |
| `SLEEP_K` | 45 passes (0.5 s) | this many still passes in a row: ready; asleep unless it touches a body that isn't ready |

The defaults build the same engine as before the knobs (`tools/same-output.sh`: identical).

**Suggested:**
- css-physics: `SLEEP_DX=0.12 SLEEP_DA=0.0128` (x4a16: ×4 and ×16).
- css-fps: `SLEEP_DA=0.0128` (a16). Any raised `SLEEP_DX` keeps css-fps's lab stack awake (below).

## Tools

- `rewake.js page [ms]`: runs the page's first scene until every body has slept for 1 s. Then it reloads the page
  from that state, with every body awake and at rest, and runs it again. A body that slept at rest hardly moves the
  second time; one frozen mid-motion (tipping, sliding) carries on. That is the cost of sleeping too eagerly: `worst`
  is the largest move after the re-wake.
- `sweep.sh`: settings × encodings × scenes (32-body rain and tower; scenes.json's 8-body flip, yaw180, r1, r7).
- css-fps: `css-fps/experiments/sleep/drop.js` drops the lab's bodies from random poses (seeded), then re-wakes them at
  rest; `css-fps/experiments/sleep/sweep.sh` runs it over the settings.
- Comparison pages for a look by hand: `SLEEP_DX=0.12 SLEEP_DA=0.0128 FPS_ENV="SLEEP_DX=0.03" NAME=compare-sleep bash
  experiments/orient/compare.sh` (every encoding, both projects).

## Results

Chromium, mini PC, one trajectory per cell, so small differences are noise. Each cell is settle time / largest move
on re-wake. "never" means that after 20 s some bodies were still awake.

| setting (DX, DA) | rain quat | rain mrp | flip quat | flip mrp | r7 quat | r7 mrp | yaw180 | tower |
|---|---|---|---|---|---|---|---|---|
| base (0.03, 0.0008) | 8.2 s / 0.03 px | never (9 awake) | never | 17.8 s / 159 px | 6.6 s | 7.0 s | | 2.1–3.1 s |
| x2 (0.06, 0.0016) | 8.7 s | never (17) | never | 15.0 s / 182 px | 3.9 s | 4.0 s | | 1.7–1.8 s |
| x4 (0.12, 0.0032) | 12.7 s / 1.9 px | never (4) | never | 13.1 s / 1.5 px | 1.9 s | 1.9 s | | 1.7 s |
| a16 (0.03, 0.0128) | 8.2 s | never (9) | never | 14.4 s / 2.2 px | 7.0 s | 7.2 s | | |
| **x4a16 (0.12, 0.0128)** | **9.3 s / 1.7 px** | **12.1 s / 1.5 px** | **1.7 s / 3.5 px** | **1.1 s / 0.3 px** | **2.0 s** | **2.1 s** | **1.0 s / 0.9 px** | **1.7 s** |

x4a16 settles r1 too (2.2 s), in both encodings. Rewake moves not given are under 1.3 px.

**Why rain-MRP never slept.** One box (body 9, 26×13×26) lay tilted 28° on others and rocked every step: 0.010–0.015
rad of turn and about 0.05 px of move. Frame to frame its orientation hardly drifted, so it went back and forth. The
rock is in the position correction, which the stored velocity leaves out, so the "undid the last step" test misses
it. The boxes touching it were ready but blocked (`bk`).
- A `SLEEP_DA` below the rock (×4: 0.0032) leaves it awake.
- A `SLEEP_DA` above it alone (a16) also leaves it awake: its 0.05 px move is over `SLEEP_DX`.
- With both raised it sleeps.

quat's upside-down boxes (flip) are the same kind of jitter, and x4a16 puts them to sleep in 1.7 s.

**css-fps.** The lab's six bodies were dropped from random poses (four seeds, quat and mrp):
- Every setting settled them in 1.7–2.9 s.
- The one failure was seed 2 quat, at base and a16: re-woken at rest, a cube slid 65 px without turning and never
  slept (creep under 2.7 px/s). With x4 or x4a16 it sleeps after 1.2 px; with MRP it never creeps.

But the lab's own stack of three cubes never sleeps once `SLEEP_DX` is raised (x2 is enough). With the stricter
default their counts run within a pass of each other (33, 33, 32 at 0.7 s); with a raised `SLEEP_DX` they run 2–3
passes apart (38, 37, 35). The bottom cube is ready
while the middle one is, and the middle one is blocked by the top, so the bottom cube sleeps alone. The top cube then
drops 0.5 px, which restarts the counts and wakes the bottom one, and this repeats forever (smoke: "the room never came
to rest", 17 of 19). a16 leaves `SLEEP_DX` alone and passes smoke.

**What didn't work** (HISTORY.md "Sleeping a cluster at once"): wake hysteresis, a global hold (no ready body sleeps
while any is blocked), and blocking at two hops. Each made clusters sleep together, which fixed the lab stack and cut
wakes. But each also froze slowly tipping bodies, because the wake cascade that re-checks early sleepers was gone:

| | rain quat | rain mrp | flip quat |
|---|---|---|---|
| x4a16 | 9.3 s / 1.7 px | 12.1 s / 1.5 px | 1.7 s / 3.5 px |
| + global hold | 5.5 s / 5.9 px | 7.8 s / 24 px | 2.7 s / 154 px |
| + two hops | 5.6 s / 5.8 px | 7.9 s / 11 px | 2.6 s / 154 px |
| + wake hysteresis ×2 | 12.2 s / 2.9 px | 7.4 s / 12.6 px | 2.1 s / 160 px |

The cost of x4a16: a body slower than 10.8 px/s and 1.15 rad/s for 0.5 s goes to sleep. The worst re-wake move was
3.5 px (flip quat, one box). Speed per pass is unchanged: the same expressions with other constants.
