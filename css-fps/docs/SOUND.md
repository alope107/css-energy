# Sound: how { Cascade } played it, and how to bring it back

(The presentation page's music, from 2026-12-16, is separate: one song started by the show's button through an
`<object>` that loads only once rendered, `music/README.md`. It needs no per-pass state, so none of the costs below.)

{ Cascade } had sound effects from 2026-11-29 to 2026-12-16: a whoomp when portal A or B opened, a buzz for a rift
shot that couldn't land, and a door sound for reset. They were removed on 2026-12-16 because they weren't worth what
they cost. The last commit that has them is **a11fd34** (main). To restore the files, run
`git checkout a11fd34 -- css-fps/sfx css-fps/tools/sound.js`, then redo the wiring below by hand. Reverting the
removal commit also works, but later work on the engine will make that revert conflict.
`experiments/sound/README.md` has every other way that was tried and why it lost. Its harnesses read `sfx/*.ogg`, so
restore `sfx/` before running them.

## What it cost

Measured on removal (2026-12-16; `tools/walkcost.js` through `../shared/js/ab.js`, interleaved, unleased, load 3-6),
style per walking pass without the sound against a11fd34: with a rift gun in hand **0.85x** (10 rounds, IQR
0.78-0.88), with the tractor 0.90x (8 rounds, IQR 0.83-1.01: mostly noise, but `#snd` restyled every pass whatever
the gun). Where it went:

- **The landing test on every pass.** Before the press, the sound had to know whether a rift shot at the aim would
  land, so the rift ray (`gen.py` "rift gun (L0)", the props up to `pbk`: ~15 KB of calc on `#L0`) ran on every pass
  while a rift gun was held, gated on `rg` (`sign(WPr)`), and wrote the register `AL = 1 - pbk`. Without the sound it
  runs only on the shot's own pass (`ps`). Measured 2026-12-06 (`experiments/elemcost.js GUN=1`, interleaved,
  unleased): `#L0` cost 2.4 ms a pass when the test ran every pass, ~1.55 ms when it ran one pass in 4, and ~1.3 ms
  when it ran on the press only, out of a ~19 ms walking pass. Branch `shot-gate` (9cf2d9c) has the one-in-4 counter
  (`PC`). Its 3559576 is the press-only build, in which a blocked shot played its portal's whoomp instead of the buzz.
- **A register and a camera property**: `AL` (read back on `#LS`), `--cal` on `.view` (explicit inherit on `#snd`).
- **`#snd` restyled on every pass** (it read `--cal`, a per-pass value of `.view`). It held its own out-of-process
  frame, with Chrome's audio output (~90 MB) after the first sound.
- **A history entry per grid click** (form submissions always push): Back stepped through every shot before it left
  the page.
- **~110 KB** of inline sound per build (`out/sfx/gate.<hash>.html`), and `dist/_headers` to cache it.

## How it worked (no script)

Every shot is a click, so the click itself loaded a page that played the sound:

1. **The click.** The pointer grid was `<label class="gr" for="sb">` (page.html), a label for a hidden submit button
   outside `#app`: `<form id="sf" action="sfx/gate.html" target="snd"></form><button id="sb" type="submit" form="sf"
   hidden></button>`. Every click on the grid submitted the form into the iframe named `snd`. A hidden button never takes
   the focus (Blink focuses a label's control only if it's mouse-focusable), so the keys kept working. The quality
   picker and the click-to-play layer sit outside the label, so they made no sound. Today the grid is a plain
   `<div class="gr">`, as it was before the sound. Its click toggles `#jp` (like Enter), and `--mph` keeps that toggle
   from counting as a gun change.
2. **The frame.** `.view` held one `<iframe id="snd" name="snd" tabindex="-1" sandbox="allow-scripts" allow="autoplay *"
   src="about:blank">`. It was sandboxed to get an opaque origin and a process of its own, so the sound page loaded
   without waiting for the engine's style passes. `allow-scripts` only lifts the sandbox's block on autoplay;
   `allow="autoplay *"` lets the click count as the activation. It must not be `visibility: hidden`: hidden, the frame
   was throttled and kept its old size.
3. **The choice: the frame's width.** The sound page was an `<audio autoplay>` with one `<source media=…>` per sound, and
   `<source media>` is evaluated against that page's viewport, i.e. the iframe's size. `#snd`'s width encoded what the
   click would do, 10 px a step: 10 nothing (the tractor, a touch gun tile), 20 portal A opens, 30 portal B, 40 a
   blocked rift shot, 70 reset:
   ```css
   #snd{position:absolute;left:0;top:0;height:1px;border:0;pointer-events:none;--cal:inherit;
     width:calc((ON0 * (RIFT * (round(var(--cal)) * (var(--wpr) + 1) + (1 - round(var(--cal))) * 4) + 1 - RIFT)
                 + ON1 * 7 + ON2) * 10px)}
   /* RIFT = min(1, var(--wpr)); ONk = max(0, 1 - abs(var(--snz) - k)) */
   ```
   `--snz` (ui.css, an inherited `<integer>` on `#app`) said what the pointer was on: 0 the game, 1 the reset tile
   (`#app:has(__GR__>b>.q:hover)`, on touch `.qt.qr`), 2 a touch tool bar gun tile (`.qt:not(.qr)`). It was inherited,
   not a rule `#app:has(…) #snd`, because `#snd` restyled every pass and that `:has()` cost ~0.15 ms each time.
4. **Settled before the press.** The width had to come from state that was settled before the press (the gun `WP`, and
   `AL`), not from the shot's own pass: the page loads ~50 ms after the button comes up, which on a loaded machine is
   before the engine has seen the press (a second A shot played B's sound). Hence the landing test on every pass,
   above. Tractor sounds were tried and dropped: the tractor acts on the press, before the page loads on the click, so
   reading `GI` needed a 0.8 s delayed copy (`--hgs`).
5. **The page.** `sfx/gate.html`, a template:
   ```html
   <!doctype html><meta charset="utf-8"><title>{ Cascade } sound</title>
   <audio autoplay><source media="(15px < width < 25px)" type="audio/ogg" src="__SOUND_A__"><source media="(25px < width < 35px)"
   type="audio/ogg" src="__SOUND_B__"><source media="(35px < width < 45px)" type="audio/ogg" src="__SOUND_X__"><source
   media="(65px < width < 75px)" type="audio/ogg" src="__SOUND_R__"></audio>
   ```
   `build.py` filled in each `__SOUND_k__` as a `data:audio/ogg;base64,…` URI and wrote the page to
   `out/sfx/gate.<sha256[:10]>.html`, so it was named by its content. It rewrote the form's `action` to that name. The
   sounds were inline because a sandboxed frame's own requests miss the HTTP cache (an opaque origin's cache partition
   is its own). `make dist` wrote `dist/_headers` (`/sfx/*  Cache-Control: public, max-age=31536000, immutable`).
   Without it, Cloudflare revalidated the page on every click, a round trip per sound.

What you got: any number of sounds from one frame, nothing piling up (a click replaces the page, which cuts off a sound
still playing). It played from `file://` too. Latency was ~100-250 ms after the button came up, plus the click's
length. Nothing played before the page's first click (Chrome's autoplay policy; the first shot is a click anyway). The
first sound came later than the rest, because Chrome had to start its audio output.

The check was `tools/sound.js` (`make sound`, ~3 min, over HTTP via `../shared/js/serve.js`). It covered: nothing
before a click, A and B each play their sound, a second shot plays again (within 400 ms of the press), a shot at a
block's side buzzes, reset, the tractor, Enter and Space play nothing, and 30 shots in a row each play, all in one
frame.

Hard limits found along the way:
- Chrome allows 1000 frames per page. A lazy iframe counts as a frame from the start.
- No CSS mechanism recycles frames without a click or a timer.
- Form submissions push a history entry even to the same URL.
- `<object>` can't autoplay inside a sandboxed page.
- A media document in an opaque origin loads its media under CORS.

All of these are detailed in `experiments/sound/README.md`.

## The sounds (all CC0, by Kenney)

| File | What it played | Source file | Pack | sha256 (start) |
|---|---|---|---|---|
| `portal-a.ogg` | portal A opening (the lower whoomp, ~140 Hz) | `Audio/forceField_001.ogg` | Sci-Fi Sounds 1.0 | `5574e69d…` |
| `portal-b.ogg` | portal B opening (the higher one, ~230 Hz) | `Audio/forceField_002.ogg` | Sci-Fi Sounds 1.0 | `051b0eaf…` |
| `blocked.ogg` | a rift shot that can't land (a 0.3 s buzz) | `Audio/error_006.ogg` | Interface Sounds 1.0 | `a97513d7…` |
| `reset.ogg` | reset (a lab door, 0.5 s) | `Audio/doorOpen_001.ogg` | Sci-Fi Sounds 1.0 | `8c204ca9…` |

All four were unchanged copies, under Creative Commons Zero (http://creativecommons.org/publicdomain/zero/1.0/):
- **Sci-Fi Sounds 1.0**: https://www.kenney.nl/assets/sci-fi-sounds. Taken from
  https://opengameart.org/content/sci-fi-sounds, `sci-fi_sounds.zip`, sha256
  `119340f351a5098ad814f78719438c0da355a9ce8a4c8a3af6a8d48aa3d49e04`.
- **Interface Sounds 1.0**: https://www.kenney.nl/assets/interface-sounds. Taken from
  https://opengameart.org/content/interface-sounds, `kenney_interfaceSounds.zip`, sha256
  `f2193d072726d6758a5f7871b2dcc54dcce0d5c35c6f0a62f92549b327c81232`.

The packs' license files were in `sfx/` (`kenney-License.txt`, `kenney-interface-License.txt`; at a11fd34). The user
requires CC0 for downloaded assets, with the source and author recorded.

Tried and dropped (the user's call): tractor sounds (`laserSmall_004`, `laserLarge_000`). Looked at and not used: the
Sci-Fi pack's other `forceField` sounds (too like the portals), `thrusterFire` and `computerNoise` (5 s loops),
Interface Sounds' `glitch` (20 ms ticks), IgnasD's "Portal sound" (https://opengameart.org/content/portal-sound, CC0:
a charge-up rather than a whoomp).

## If it comes back

- Use the press-only landing test (3559576 on `shot-gate`) unless the buzz is wanted. Without the test, a blocked shot
  plays its portal's whoomp. The one-in-4 counter (`PC`, f8e1cfb) keeps the buzz for ~0.25 ms a pass.
- Read `AL` only from a leaf directly in `.view` (as `#snd` did). Reading it anywhere in `.hud` made every walking pass
  restyle the boxes' faces and the windows' walls (~1.6x the restyles).
- Keep the grid inside the label and the hidden button outside `#app`. A link instead of a label takes the focus on
  mouse down, and then Space, Enter and the arrows stop working.
