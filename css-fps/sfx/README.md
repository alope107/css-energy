# Sounds

| File | What it is | Source | License |
|---|---|---|---|
| `portal-a.ogg` | portal A opening (the lower whoomp, ~140 Hz) | `Audio/forceField_001.ogg` | CC0 1.0 |
| `portal-b.ogg` | portal B opening (the higher one, ~230 Hz) | `Audio/forceField_002.ogg` | CC0 1.0 |

Both come unchanged from **Sci-Fi Sounds 1.0** by Kenney (www.kenney.nl), created 2020-10-11:
- the pack's page: https://www.kenney.nl/assets/sci-fi-sounds
- the copy these were taken from (2026-11-29): https://opengameart.org/content/sci-fi-sounds, file
  `sci-fi_sounds.zip` (sha256 `119340f351a5098ad814f78719438c0da355a9ce8a4c8a3af6a8d48aa3d49e04`)
- the pack's own license file is `kenney-License.txt` here: Creative Commons Zero,
  http://creativecommons.org/publicdomain/zero/1.0/ (credit optional; given here anyway).

Looked at and not used: IgnasD's "Portal sound" (https://opengameart.org/content/portal-sound, CC0): a 0.57 s rise
that peaks at the end and cuts off, a charge-up rather than a whoomp.

`gate.html` is the template of the page the game's sound iframe loads on every click: an `<audio autoplay>` with
both sounds as `<source media=…>`, which `build.py` fills in as `data:` URIs and writes to `out/sfx/gate.<hash>.html`
(named by its content).

## How the page plays them without script

The pointer grid is a `<label>` for a hidden submit button, so every click on it submits a form into one sandboxed
iframe (`#snd`), which loads `gate.html` again. The game sizes that iframe to what the click does: 10 px wide nothing,
20 px it opens portal A, 30 px portal B (the gun, and whether a shot at the aim would land; `gen.py`, "Portal sounds";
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
  page is downloaded (76 KB).
- `node tools/sound.js out/riftlab.html` (`make sound`) checks it.
- Why this way and not another: `../experiments/sound/README.md`.
