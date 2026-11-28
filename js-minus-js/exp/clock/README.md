# The current date and time in CSS, without a dynamic server

Explored 2026-11-28 (branch `css-clock`), headless Chromium 153. Question: can a script-free page know what time it is, with no server
that computes anything? Two routes work in Chrome; everything else checked is a dead end or needs a server.

| | [Picker](#1-the-picker-one-gesture-no-network) (`picker.html`) | [Dictionary clock](#2-the-dictionary-clock-no-gesture-a-static-host) (`dict/`) |
|---|---|---|
| Needs | one user action: open the date picker, press Enter | a static host that sets headers by path (Cloudflare `_headers`) |
| Gives | local date and time, to the second | UTC date and time, to the second (the host's clock, not the visitor's) |
| Takes | instant | ~8 s (6 levels, delays tuned on localhost) |
| Network | none | ~200 dictionary loads + ~260 probes per visit |
| Measured | every field right for 7 values incl. 12 AM / PM; the picker gave the harness's time | 4 runs, 0.3–0.4 s behind the harness clock (whole seconds); one run crossed a minute mid-narrowing and still read right |

## What js-minus-js already does, and what each trick offers here

| Trick (where) | What it reads | For the time |
|---|---|---|
| Editor readback: AsciiProbe font, `anchor-size()` of a sentinel (ARCHITECTURE §4) | text typed into a contenteditable, a column per frame | the font idea carries over: `dn.woff2` turns a field's digits into its width |
| The CPU's clock `--t` (600/s), frame-locked scans, scroll/view timelines (§3.1, §4) | time since load or since Run | relative only; used here to keep counting once the time is known |
| The modem: lazy iframes as tall as the request, fragment scroll back (§3.8) | anything the gateway answers | the gateway is a dynamic server ✗. Its other half, a child reading the size its parent gives it as `100vh`, carries the dictionary clock's fields down |
| font-disk: `unicode-range` faces fetched lazily (ENGINE_NOTES 65, branch `font-disk`) | bytes of static files | static data has no time in it ✗ |
| CORS JSON, wrong-encoding CSS, JSONP via noembed (66–68, `font-disk`) | numbers from third-party APIs | a time API would work, but it is someone else's dynamic server ✗ |
| Responsive iframes, `frame-sizing: content-height` (51) | a number from a child document | a way to bring the dictionary clock's result up to the page (not done) |
| node.css: DevTools file server, `--log-file`, an extension (92–99, `node-css`) | a forwarding browser | a browser as server, with flags ✗ |
| Text fragments (`textfrag`) | nothing the modem doesn't | ✗ |
| paint's dictionary store (`paint/`) | `Use-As-Dictionary` entries, by probes that decode or fail | **the clock**: a dictionary's lifetime is an HTTP freshness lifetime, and `Expires` makes it end at an absolute time |

## Where Chrome compares anything with the wall clock

Blink's renderer reads `base::Time::Now()` for rendering only in form controls (`html/forms`): the temporal inputs'
`DefaultValueForStepUp` (spin buttons where fields aren't split), the year field's arrow-up from empty
(`CurrentFullYear`), and the pickers' `Day.createFromToday()` / `Time.currentTime()`. The network service compares
it with cookie expiry, HTTP cache freshness and shared-dictionary expiry. Checked and rejected:

- **SMIL `begin="wallclock(…)"`**: not implemented (no `wallclock` in `core/svg/animation`).
- **Cookie `Expires`**: compared with the clock, but a static host never answers differently, and CSS can't read cookies.
- **HTTP cache `Expires`**: compared with the clock, but a cache hit and a refetch of the same static bytes look
  alike to CSS (timing aside). Dictionaries are the one cache-lifetime thing whose presence a probe can see.
- **`prefers-color-scheme`** under an OS dark-mode schedule: opt-in and day/night only.
- **Origin-trial tokens** (expiry checked locally, a feature `@supports` sees), **TLS validity**, **signed
  exchanges**: the signed artifacts can't be made for arbitrary times.
- **`document.lastModified`** (now when the response has no `Last-Modified`): script only.

## 1. The picker: one gesture, no network

`picker.html` (+ `mkfont.py` → `dn.woff2`; harness `picker.js`). An empty `<input type="datetime-local" step="1">`'s
picker opens on today and the current time, and Enter (or clicking Set) commits them: `2026-11-28T16:48:46` in
headless Chrome after Alt+↓, Enter. CSS then reads the input back:

- Each field (`::-webkit-datetime-edit-year-field` …) is drawn in `dn.woff2`: every glyph advances 0, and under
  feature `dnum` a digit with k digits after it advances digit × 10^k units (GPOS contextual, as font-disk's
  `mkfields.py`), `A` 1 and `P` 13. At 1,000 px a field is exactly as wide as its value. Field order and 12 / 24 h
  follow the locale; the fields' pseudo-elements name each one, so neither matters.
- Each field names an anchor (`anchor-name` on the UA shadow pseudo-elements works). The input's own width is useless:
  Blink fixes `::-webkit-datetime-edit` at the widest value each field could hold (`DateTimeEditElement`,
  `MaximumWidth`), and `field-sizing` doesn't change it.
- One reader box, `width: calc(S + 64 Mi + 4096 H)`, `height: calc(D + 32 Mo + 512 AP + 8192 (Y − 1900))` from
  `anchor-size()`, decoded from `100cqw` / `100cqh` in one element (registered integers over 6 digits lose precision
  crossing `var()`, ENGINE_NOTES 2). Fields' UA padding (1 px a side) is zeroed. The box's containing block must hold
  the input, or the anchors don't resolve, so readers can't nest.
- `input:required:valid` starts an animation that adds the seconds since.

Limits: needs the gesture; the date doesn't roll over months at midnight (the demo adds days); a locale with
non-ASCII digits would read 0.

## 2. The dictionary clock: no gesture, a static host

`dict/mksite.py` → `dict/site/` (static files, `_headers`, `_redirects`); harnesses `dict/probe.js` (the facts) and
`dict/clock.js` (the page). Serve it with `node ../paint/serve.js exp/clock/dict/site 8766`.

The facts (`probe.js`, headless Chromium 153, paint's `serve.js`):

1. A dictionary response with `Expires: T` and no `max-age` registers only if T is ahead, and stops matching at T,
   with the page open: alive 0.88 s before, gone 0.02 s after. Chromium: expiration = `Expires − Date`
   (`shared_dictionary_storage.cc` `CalculateExpiration`), matched while `response_time + expiration > Now()`. Since
   `Date` is the host's, the clock shown is the host's, offset by latency, whatever the visitor's clock says.
2. T can be one path segment, so one `_headers` rule with a placeholder serves every threshold. Chrome parses HTTP
   dates with NSPR's `PR_ParseTimeString`, which skips `,` `;` `(` `)`: `28,Nov,2026,16:55:24` works (GMT by
   default), and so does ISO `2026-11-28T16:55:24Z`. Dashes don't: a `-` before digits after a word is a zone offset,
   so `28-Nov-2026-16:55:24-GMT` parses to another time.
3. The `match` pattern must not contain the date: in URLPattern a `:` starts a named group. So a threshold is
   `…/d/<candidate>` with the date built from placeholders in `Expires`, and `match` names the path.
4. NSPR normalises an overflowing field (`17:02:75`, `31,Nov` → Dec 1) but reads at most two digits per time part.

The page narrows one field per level, six levels: year, month, day, hour, minute, second. A level's document lives
at a path that spells what the levels above found (`/c/2026/Nov/28/`). Its relative URLs therefore spell its
thresholds: `d/16` → `Expires: 28,Nov,2026,16:00:00`. It registers one dictionary per candidate (`<img>`), waits
until all have loaded (their 1 px widths sum, then +150 ms), and shows one probe per candidate. The probes still
decoding are the candidates still ahead, so the field is the count of the others. The next level is one `<object>`
per candidate; a style query on the field shows one, 1.2 s after the field last changed. Known values travel down as
the object's size (width 900 + packed date, height 298 + hour·60 + minute), read as `100vw` / `100vh`. The last
level counts on from its probes with an animation. The second level's candidates run 01–99, so a minute that ends
during the narrowing still reads right (seen live: the minute level read 03, the second level 60).

Things that bit:

- CSS `url()` resolves against the stylesheet, so the levels' CSS is inline.
- A keyframe can't animate `display` from `none`, and a `display: none` element runs no animation. Gates animate a
  registered `--go` on an always-shown ancestor, and the child reads `display: if(style(--go: 1): …)`.
- Each candidate's gate is its own `@keyframes` name. One shared name doesn't restart its delay when the matching
  rule changes.

Open, not checked:

- **Cloudflare**: several placeholders in one header value (`Expires: :dd,:mo,:y,:hh::mi::c`, with `::` between
  them), and whether it adds a `Cache-Control` that overrides `Expires`. Paint already relies on one placeholder per
  value. A preview deploy would settle it.
- **Latency**: the gates are fixed delays. Over the internet a probe can still be pending at 1.2 s and read as
  "past", so they need a sentinel or a retry, as paint has.
- **Budget**: ~200 dictionaries per visit, against Chrome's 500 per top-level site.
- **Time zone**: the result is UTC. A no-script page can't learn the visitor's zone (the picker route gives local time).
- **js-minus-js**: a `Date.now()` would need the result in the page's registers. That means bringing it up from the
  innermost object (a fragment scroll, ARCHITECTURE §3.8, or a responsive iframe, ENGINE_NOTES 51), or the picker's
  reader as a register.
