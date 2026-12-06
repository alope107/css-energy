# Sounds

| File | What it plays | Source file | Pack | License |
|---|---|---|---|---|
| `portal-a.ogg` | portal A opening (the lower whoomp, ~140 Hz) | `Audio/forceField_001.ogg` | Sci-Fi Sounds | CC0 1.0 |
| `portal-b.ogg` | portal B opening (the higher one, ~230 Hz) | `Audio/forceField_002.ogg` | Sci-Fi Sounds | CC0 1.0 |
| `blocked.ogg` | a rift shot that can't land (a 0.3 s buzz) | `Audio/error_006.ogg` | Interface Sounds | CC0 1.0 |
| `pick.ogg` | a tractor click (a falling zap, 0.4 s) | `Audio/laserSmall_004.ogg` | Sci-Fi Sounds | CC0 1.0 |
| `launch.ogg` | a tractor launch (a deep falling sweep, 0.7 s) | `Audio/laserLarge_000.ogg` | Sci-Fi Sounds | CC0 1.0 |
| `reset.ogg` | reset (a lab door, 0.5 s) | `Audio/doorOpen_001.ogg` | Sci-Fi Sounds | CC0 1.0 |

All six are unchanged copies of files from two packs by **Kenney** (www.kenney.nl), each under Creative Commons Zero,
http://creativecommons.org/publicdomain/zero/1.0/ (credit optional; given here anyway):
- **Sci-Fi Sounds 1.0**, created 2020-10-11. The pack's page: https://www.kenney.nl/assets/sci-fi-sounds. Taken from
  https://opengameart.org/content/sci-fi-sounds (uploaded there by Kenney), file `sci-fi_sounds.zip` (sha256
  `119340f351a5098ad814f78719438c0da355a9ce8a4c8a3af6a8d48aa3d49e04`): the portals on 2026-11-29, the tractor and
  reset sounds on 2026-12-06 (the same zip, checked against that hash). Its license file: `kenney-License.txt`.
- **Interface Sounds 1.0**, created 2020-02-11. The pack's page: https://www.kenney.nl/assets/interface-sounds. Taken
  on 2026-12-06 from https://opengameart.org/content/interface-sounds (uploaded there by Kenney, marked CC0), file
  `kenney_interfaceSounds.zip` (sha256 `f2193d072726d6758a5f7871b2dcc54dcce0d5c35c6f0a62f92549b327c81232`). Its
  license file: `kenney-interface-License.txt`.

The files' own sha256, to check a copy against its pack: portal-a `5574e69d…`, portal-b `051b0eaf…`, blocked
`a97513d7…`, pick `a464e344…`, launch `a56d9579…`, reset `8c204ca9…`.

Looked at and not used: the Sci-Fi pack's other `forceField` sounds for the tractor (too like the portals' whoomps),
its `thrusterFire` and `computerNoise` (5 s loops), Interface Sounds' `glitch` (20 ms ticks); IgnasD's "Portal sound" (https://opengameart.org/content/portal-sound, CC0): a 0.57 s rise
that peaks at the end and cuts off, a charge-up rather than a whoomp.

`gate.html` is the template of the page the game's sound iframe loads on every click: an `<audio autoplay>` with
every sound as a `<source media=…>`, which `build.py` fills in as `data:` URIs and writes to `out/sfx/gate.<hash>.html`
(named by its content).

## How the page plays them without script

The pointer grid is a `<label>` for a hidden submit button, so every click on it submits a form into one sandboxed
iframe (`#snd`), which loads `gate.html` again. The game sizes that iframe to what the click does: 10 px wide nothing,
20 px it opens portal A, 30 px portal B, 40 a blocked rift shot, 50 a tractor pick, 60 a launch, 70 reset (the gun,
whether a shot at the aim would land, whether a body is held; `gen.py`, "Portal sounds";
`docs/ARCHITECTURE.md` §4), and the audio's `<source media>` picks the sound by the page's width. So:
- Any number of sounds, one frame, nothing piling up. A click replaces the page, so it cuts a sound still playing.
- **Every click on the grid adds a history entry** (form submissions always push, `../experiments/sound/README.md`):
  Back steps through them before it leaves the page.
- Any static server: the repo-root `http.server`, Cloudflare's static assets.
- On the web, make `sfx/` cacheable for good: `make dist` writes `dist/_headers` (`Cache-Control: public,
  max-age=31536000, immutable`, safe because the page is named by its content). Without it (Cloudflare's default
  revalidates every time) each sound costs a round trip. The sounds are inline because a sandboxed frame's own
  requests miss the HTTP cache (an opaque origin's cache partition is its own).
- The sound starts when the button comes up (a click), ~100-250 ms after that here, plus the click's length.
- From `file://` it plays too (the page loads on the click, and its sounds are inline).
- No sound before the page's first click (Chrome's autoplay policy); the first shot is a click, so that's moot. The
  first sound of a page comes later than the rest: Chrome starts its audio output (~90 MB, once), and on the web the
  page is downloaded (162 KB, all six sounds; once, then cached).
- `node tools/sound.js out/riftlab.html` (`make sound`) checks it.
- Why this way and not another: `../experiments/sound/README.md`.
