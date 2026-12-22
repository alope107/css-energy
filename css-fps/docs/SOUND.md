# Sound effects: how { Cascade } played them, and how to bring them back

The game had a whoomp when portal A or B opened, a buzz for a rift shot that couldn't land, and a door sound for reset.
They were removed as not worth their cost. The last commit with them is **a11fd34**: `git checkout a11fd34 --
css-fps/sfx css-fps/tools/sound.js css-fps/experiments/sound`, then redo the wiring below by hand (reverting the removal
would conflict with later engine work). The show page's music is a different mechanism with no per-pass cost
(`music/README.md`).

## What it cost

Style per walking pass, without the sound against a11fd34 (`tools/walkcost.js` through `ab.js`, interleaved,
unleased): rift gun in hand **0.85x**, tractor 0.90x. Where it went:

- **The landing test on every pass.** The sound had to know before the press whether a rift shot at the aim would land,
  so the rift ray (`gen.py` "rift gun (L0)", the props up to `pbk`, ~15 KB of calc on `#L0`) ran every pass while a
  rift gun was held and wrote a register `AL = 1 - pbk`. `#L0`: 2.4 ms a pass that way, ~1.55 ms on one pass in 4
  (branch `shot-gate` f8e1cfb, a counter `PC`), ~1.3 ms on the press only (3559576: a blocked shot then played its
  portal's whoomp instead of the buzz), of a ~19 ms walking pass. Today it runs on the shot's pass only.
- `AL` read back on `#LS`, `--cal` on `.view`, and `#snd` restyled every pass (it read `--cal`).
- A history entry per grid click (form submissions always push): Back stepped through every shot.
- ~110 KB of inline sound per build, and `dist/_headers` to cache it.

## How it worked (no script)

Every shot is a click, so the click loaded a page that played the sound:

1. **The click.** The grid was `<label class="gr" for="sb">`, a label for a hidden submit button outside `#app`:
   `<form id="sf" action="sfx/gate.html" target="snd"></form><button id="sb" type="submit" form="sf" hidden></button>`.
   A hidden button never takes the focus (Blink focuses a label's control only if it's mouse-focusable), so the keys
   kept working. (A link instead takes the focus on mouse down: Space, Enter and the arrows stop working.)
2. **The frame.** `.view` held `<iframe id="snd" name="snd" tabindex="-1" sandbox="allow-scripts" allow="autoplay *"
   src="about:blank">`: sandboxed for an opaque origin and a process of its own (not sandboxed, it waited behind the
   engine's style passes: 300-700 ms); `allow-scripts` only lifts the sandbox's autoplay block; `allow="autoplay *"`
   lets the click count as activation. Not `visibility: hidden`: then it was throttled and kept its old size.
3. **The choice: the frame's width**, 10 px a step (10 nothing, 20 portal A, 30 portal B, 40 blocked, 70 reset):
   ```css
   #snd{position:absolute;left:0;top:0;height:1px;border:0;pointer-events:none;--cal:inherit;
     width:calc((ON0 * (RIFT * (round(var(--cal)) * (var(--wpr) + 1) + (1 - round(var(--cal))) * 4) + 1 - RIFT)
                 + ON1 * 7 + ON2) * 10px)}
   /* RIFT = min(1, var(--wpr)); ONk = max(0, 1 - abs(var(--snz) - k)) */
   ```
   `--snz` (an inherited `<integer>` on `#app`): 0 the game, 1 the reset tile, 2 a touch tool bar tile. Inherited,
   not a rule `#app:has(…) #snd`, which cost ~0.15 ms a pass.
4. **Settled before the press.** The width had to come from state settled before the press (`WP`, `AL`): the page
   loads ~50 ms after the button comes up, on a loaded machine before the engine has seen the press.
5. **The page**, `sfx/gate.html`, picks by its viewport (the iframe's size) with `<source media>`:
   ```html
   <!doctype html><meta charset="utf-8"><title>{ Cascade } sound</title>
   <audio autoplay><source media="(15px < width < 25px)" type="audio/ogg" src="__SOUND_A__"><source media="(25px < width < 35px)"
   type="audio/ogg" src="__SOUND_B__"><source media="(35px < width < 45px)" type="audio/ogg" src="__SOUND_X__"><source
   media="(65px < width < 75px)" type="audio/ogg" src="__SOUND_R__"></audio>
   ```
   `build.py` inlined each sound as a `data:audio/ogg;base64,…` URI (a sandboxed frame's requests miss the HTTP cache)
   and wrote `out/sfx/gate.<sha256[:10]>.html`; `dist/_headers` cached `/sfx/*` for good (else Cloudflare revalidated
   on every click).

Latency ~100-250 ms after the button came up. Nothing before the page's first click (autoplay policy). The check was
`tools/sound.js` (`make sound`, over HTTP).

## What else was tried (headless Chromium 153, press to sound)

- Lazy sandboxed iframes, one per opening (shipped first): ~180-250 ms, but capped: Chrome allows 1000 frames per
  page, and a lazy iframe counts from the start.
- The iframe pointing at the `.ogg` itself: a media document in an opaque origin loads its media under CORS.
- CSS showing an `<embed>`/`<object>`/`<iframe>` again never replays: Blink keeps the frame across `display` changes.
- A sandboxed bank page of `<object>` slots: objects can't take `allow="autoplay"`, nothing plays. Not sandboxed:
  330-370 ms. Lazy iframe slots in a sandboxed bank: 260-1400 ms, erratic (throttled at `opacity: 0`).
- `interactivity: inert` on the hidden button or form doesn't stop a label's submission.
- No CSS mechanism recycles frames without a click or a timer; a `<meta refresh>` would cut a playing sound.

## The sounds (CC0, Kenney)

`portal-a.ogg` (`Audio/forceField_001.ogg`), `portal-b.ogg` (`forceField_002.ogg`), `reset.ogg` (`doorOpen_001.ogg`)
from **Sci-Fi Sounds 1.0** (https://opengameart.org/content/sci-fi-sounds, `sci-fi_sounds.zip`, sha256
`119340f351a5098ad814f78719438c0da355a9ce8a4c8a3af6a8d48aa3d49e04`); `blocked.ogg` (`Audio/error_006.ogg`) from
**Interface Sounds 1.0** (https://opengameart.org/content/interface-sounds, `kenney_interfaceSounds.zip`, sha256
`f2193d072726d6758a5f7871b2dcc54dcce0d5c35c6f0a62f92549b327c81232`). Unchanged copies; the packs' licence files were
in `sfx/`. The user requires CC0 for downloaded assets, with the source and author recorded. Tractor sounds were tried
and dropped (the user's call).

## If it comes back

- Use the press-only landing test (3559576) unless the buzz is wanted; the one-in-4 counter keeps it for ~0.25 ms a
  pass.
- Read `AL` only from a leaf directly in `.view`: reading it anywhere in `.hud` made every walking pass restyle the
  boxes' faces and the windows' walls (~1.6x the restyles).
- Keep the grid inside the label and the hidden button outside `#app`.
