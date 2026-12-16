# Playing a sound from CSS: what was tried (2026-11-29)

**{ Cascade } has no sound since 2026-12-16** (`docs/SOUND.md`: how it worked, what it cost, how to bring it back;
the harnesses here read `sfx/*.ogg`: restore it first with `git checkout a11fd34 -- css-fps/sfx`). Until then it
played its portal whoomps with the shot's own click: the grid is a `<label>` for a hidden submit
button, every click loads a page into one sandboxed iframe, and that page's `<audio><source media>` plays what the
iframe's width says (`docs/ARCHITECTURE.md` §4). It costs a history entry per click, which the user accepted. Before
that it used lazy sandboxed iframes, one per opening: a cap (at most ~490 per portal: Chrome allows 1000 frames per
page) and a frame per slot from the start. The table is what was tried along the way. Times are from the mouse press to the sound's start, in
headless Chromium 153 with the desktop autoplay policy, on a machine at load 11-15 (interleaved runs, unleased; the
spread between runs is ±50 ms, so only big gaps count). The portal itself opens ~100 ms after the press.

| Way | Result |
|---|---|
| Lazy sandboxed iframes in the page, an HTML page with `<audio>` (shipped first) | ~180-250 ms median; capped; ~0.35 MB and ~2 ms of load per slot |
| The same, the iframe pointing at the `.ogg` itself (a media document) | same speed, but a media document in an opaque origin loads its media under CORS: the server must send `Access-Control-Allow-Origin` (`sbx.html`) |
| The same, not sandboxed | 300-700 ms: the frames' work waits behind the engine's style passes on the page's main thread |
| CSS showing an `<embed>`, `<object>` or `<iframe>` again | never replays: Blink keeps the frame across `display` changes (`HTMLPlugInElement::AttachLayoutTree`; `probe.html`) |
| A link around the grid targeting one iframe (unbounded) | the link takes the focus on mouse down (HTML or SVG `<a>`), so Space, Enter and the arrows stop working (`link.html`) |
| A `<label for>` a hidden submit button around the grid, a form into one sandboxed gate page that plays if its iframe's size says so (unbounded, one frame) | focus stays (Blink focuses a label's control only if it's mouse-focusable, and a hidden one isn't) and it plays (`label.html`, `g.html`), but in the game 300-800 ms (the click and the submission wait for the main thread) and **every click adds a history entry** (form submissions push even to the same URL): Back steps through them |
| One sandboxed bank page sized to the counts, `<object>` slots (frameless until displayed) | objects can't take `allow="autoplay"`: in a sandboxed page their frames have no autoplay permission, nothing plays (`bankp.html`) |
| The bank not sandboxed, objects | plays, 330-370 ms (same process) |
| The bank sandboxed, lazy iframe slots (960, or 16) | 260-1400 ms, erratic: a lazy iframe nested in an out-of-process page waits for the parent to send its visibility, and at `opacity: 0` Chrome throttles the bank (~1 s); at full opacity ~320 ms and a miss |
| Same-origin `<object>` slots holding a sandboxed iframe of the sound | 470-610 ms (the object's page commits on the main thread) |
| Inlining the sound as a `data:` URI in the page | no faster |
| A played page refreshing itself to a blank one after 1 s (to free its player) | no measurable saving (~1 MB a sound either way); a refresh over 1 s pushes a history entry |

**Using the shot's click.** The portal only opens on a click, so a click-driven navigation would be unbounded (one
frame, a fresh page per click). Two walls, both in Blink's source:
- A form submission always pushes a history entry: `LocalFrame::ShouldReplaceForSameUrlNavigation` says "Forms should
  push even to the same URL", form submissions into another window never replace, and a navigation into an
  out-of-process frame never replaces (`RemoteFrame::NavigationShouldReplaceCurrentHistoryEntry`: only fenced frames).
  Chrome's history intervention skips entries only when the page had no user activation, and every shot is a click:
  so N shots mean N presses of Back to leave the page.
- A link to the same URL does replace, but only into a same-process frame (the slow path, 300-700 ms), it takes the
  focus on mouse down (Space, Enter and the arrows stop working; `link.html`), and its URL would show in the corner
  while the pointer is over it, which is all the time.
- `interactivity: inert` on the hidden submit button or its form doesn't stop the label's submission (`inert.html`),
  so the parent can't gate it; the gate has to be in the page it loads. An `<audio>` with `<source media=…>` could
  pick A, B or nothing from that page's size without a nested frame, but the history entries stay.

**The click, as shipped.** Three things it needed:
- No nested frame in the page the click loads: `<audio>` honours `<source media=…>` (Chrome 153), evaluated
  against that page's viewport, i.e. the iframe's size (`srcmedia.html`).
- The width must come from what's settled before the press (the gun, and whether a shot at the aim would land,
  computed on every pass), not from the shot's own pass: the page loads ~50 ms after the button comes up, and on a
  loaded machine the engine hadn't seen the press yet (a second A shot played B's sound).
- The iframe must not be `visibility: hidden`: hidden, the out-of-process frame is throttled and kept its old size
  (B's shot played A's sound with the right width set).

**The network.** A sandboxed frame's own requests miss the HTTP cache (an opaque origin's cache partition is its
own): with the sound as a separate `.ogg`, every sound fetched it again, cache headers or not. Inline (a `data:`
URI) and with `sfx/` cacheable for good, a sound costs no request: 197 ms median over a 60 ms network, against 231 ms
revalidating each time (Cloudflare's default) and 285-359 ms with the separate file (a test server delaying each response, 8 shots each).

What would recycle frames, and why it isn't used: a page's frames go away only when the page navigates, and without
script that's a click (above: history and latency) or a `<meta http-equiv="refresh">` timer (it would cut whatever
sound is playing at that moment, and the nested lazy slots it needs are slow, above).

Files: `probe.*` (showing again), `lazy.*` (a lazy iframe loads once, only over HTTP), `sbx.*` (CORS in an opaque
origin: media document vs `<audio>`), `link.*` (links take the focus), `label.*` + `g.html` (the label and form gate),
`bankp.*` + `bank3.html` (objects in a sandboxed bank don't autoplay), `inert.*` (`interactivity: inert` doesn't stop
a label's submission), `srcmedia.*` (`<source media>` picks by the iframe's size). Run each with an `http://` URL of its
page.
