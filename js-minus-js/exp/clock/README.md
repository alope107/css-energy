# The current date and time in CSS, without a dynamic server

Explored 2026-11-28 (branch `css-clock`), headless Chromium 153. Question: can a script-free page know what time it is, with no server
that computes anything? Three routes work in Chrome; everything else checked is a dead end or needs a server.

| | [Picker](#1-the-picker-one-gesture-no-network) (`picker.html`) | [Dictionary clock](#2-the-dictionary-clock-no-gesture-a-static-host) (`dict/`) | [Signed-expiry clock](#3-the-signed-expiry-clock-no-gesture-no-state-until-the-seconds) (`sri/`) |
|---|---|---|---|
| Needs | one user action: open the date picker, press Enter | a static host that sets headers by path (Cloudflare `_headers`) | the same host, and a build that signs every minute of the window it covers |
| Gives | local date and time, to the second | UTC, to the second (the host's clock) | UTC, to the minute from signatures (the visitor's clock), seconds from dictionaries |
| Takes | instant | 1.1 s in memory (incognito); 4–7 s on disk; 1–6 s on a revisit | minute at 0.2–0.5 s; all of it 0.4–0.6 s in memory, ~2–3 s on disk |
| Network | none | ~200 dictionary loads + ~460 probes | ~100 signed probes, then 99 dictionaries + ~250 probes |
| Size | 2 files | ~1 MB | ~0.5 MB per day of window (15 MB for 30 days; a year ~180 MB as built, ~60 MB of it signatures) |
| Measured | every field right for 7 values incl. 12 AM / PM | 32 runs, all right, within 1.3 s | 30 in memory (0.4–0.7 s), 30 on disk (1.8–3.9 s): right, within 1.1 s; 1 unexplained stall in memory, early, not seen in the next 25 |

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

## One click, without the popup showing: no

Asked after the first pass. Opening the picker writes nothing: the pickers call `setValue` only on Enter, the
arrow keys, or a click inside the popup (`time_picker.js` `onClick_` commits the current time on any click there).
The indicator opens the popup on `click`, after the mouse is up, and the popup opens beside the input, kept on
screen (`picker_common.js` `adjustWindowRect`); CSS can't style, hide or move it. The declarative routes don't
help: `<button command="show-picker">` only opens it, `command="step-up"` exists only for `type=number` (behind
`HTMLCommandActionsV2`) and `stepUp()` starts from 0, not now. The renderer's other wall-clock defaults (spin
buttons, the year field's arrow-up) need fields Chrome desktop doesn't split that way, or the keyboard. libxslt in
Chrome has no time functions (only `exsl:node-set` among the extensions), and XSLT is on its way out anyway. So the
best a click can do is two clicks with the popup briefly showing; the dictionary clock needs none.

## 3. The signed-expiry clock: no gesture, no state until the seconds

`sri/mksite.py` (with `sri/sign.js`, Node's ed25519) → `sri/site/` (generated, not committed: 15 MB for 30 days);
the fact check is `sri/fact.js`; `SITE=exp/clock/sri/site node exp/clock/dict/clock.js` runs it.

The dictionary clock pays a store write for every comparison. This one finds a comparison Chrome makes per
response, with nothing stored: **signature-based SRI**. Chrome checks any response that carries `Signature` and
`Signature-Input` headers (RFC 9421, ed25519, tag `ed25519-integrity`), whether or not the page asked for integrity,
and blocks it (`ERR_BLOCKED_BY_RESPONSE`) when a signature's `expires` is before `base::Time::Now()` or doesn't
verify (`services/network/public/cpp/sri_message_signatures.cc`, called from `url_loader.cc` for every request, not
behind a flag in 153). `fact.js`: expires in the past → blocked, in the future → loads, a wrong signature → blocked,
a malformed one → ignored (loads); with `expires = T` a probe loaded at T + 0.6 s and was blocked at T + 1.4 s (whole
seconds, `expires < now`). The same in Chrome for Testing 158.

- **Any key works.** The page asks for no particular key, so a key made at build time (`sign.js`, `key.pem`, not
  committed) signs everything. It guards nothing: a forged threshold only fools the forger's own page.
- **The signature rides in the URL.** One `_headers` rule copies it into the headers: `/t/:exp/*` →
  `Signature-Input: sig1=("unencoded-digest";sf);keyid="…";tag="ed25519-integrity";expires=:exp` and `Signature:
  sig1=::splat:` (the splat, since base64 has `/`), with a fixed `Unencoded-Digest` of the one 1 × 1 probe image.
  That digest follows a `:` too, so `sign.js` picks image bytes (a text-chunk nonce) whose base64 digest starts with
  a digit: `:<letter>…` would read as a placeholder.
- **Deployed** with js-minus-js at `/clock/`: `deploy/assemble.sh` runs `CLOCK_BASE=/clock CLOCK_OUT=<site>/clock
  sri/mksite.py` (Python stdlib and Node, ~2.5 s, a fresh key each build), so the window is 30 days from a week
  before each deploy. `PAGE=/clock/ SITE=<that dir> node exp/clock/dict/clock.js` runs it locally. Its dictionaries
  (~100 a visit, short-lived) count against the site `auberon.workers.dev`'s 500, which paint shares: open it in
  another profile.
- **Settled without a complement.** A probe is `<object type="image/png" data="/t/<T>/<sig>"><i></i></object>`: the
  image (1 px) while T is ahead, its fallback (K px) once blocked, 0 px while loading. A row of n is alive + K·blocked
  px wide, complete when alive + blocked = n.
- **The cost is enumeration.** Each threshold is a signature made at build time, so the page can only tell times it
  was built for. Minutes are affordable (525,600 a year), seconds aren't (31 million a year), so the seconds come
  from the dictionary clock's last level. Outside the window the page says so.

Two failed runs on disk were the harness, not the clock: a random port collided with a `serve.js` that a killed
run had left behind, serving the dictionary site. `clock.js` now takes a port nobody listens on.

Pages: `/` has a probe per day start of the window (one round, the day); `/d/<k>` (a file per day) has the day's
23 hour starts, then shows that hour's 59 minute starts (it holds all 24 sets; CSS shows one); then the seconds
page `/c/<Y>/<Mon>/<DD>/<hh>/<mm>/` from `dict/mksite.py`, its fields passed down as the object's size. Selectors
use small numbers only (hour and minute separately: `style()` never matches a computed integer ≥ 256).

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
5. A new dictionary is usable only once Chrome has written it (`regdelay.js`). In memory (incognito) that is
   immediate; on disk, 0.5 s for one, 1–2.5 s for 24–60 here (disk cache entry, SQLite, then `OnDictionaryWritten`).
   A probe sent sooner reads "past". The first version timed its probes with fixed delays and passed its tests only
   because the harness used an in-memory context.
6. When several dictionaries match a URL, Chrome uses the one with the longest `match` and skips expired ones (RFC
   9842 §2.2.3, `GetMatchingDictionaryFromDictionaryInfoMap`). So a broad fallback (`match="/*"`) answers exactly
   when a threshold's own dictionary has expired: a complement probe.

The page narrows one field per level, six levels: year, month, day, hour, minute, second. A level's document lives
at a path that spells what the levels above found (`/c/2026/Nov/28/`). Its relative URLs therefore spell its
thresholds: `d/16` → `Expires: 28,Nov,2026,16:00:00`. Nothing waits a fixed time:

1. It registers one dictionary per candidate (`<img>`, 1 px each once loaded). When all have loaded it loads a
   sentinel dictionary (a lazy `<img>`) and polls it every 100 ms. When a poll decodes, the writes queued before
   the sentinel have landed (in-order completion is what happens, not something the code promises).
2. Then a pair of probes per candidate: one decodes (128 px) while the candidate's dictionary is alive, the other
   (1 px, against the fallback `/b` the top page registers) once it has expired. The row is 128·alive + dead px,
   and the level is done when alive + dead ≥ candidates. Both decode for a threshold that passes between its two
   probes (n + 1; the dead count is right). At the second level the opposite order happens too, so after 1 s it
   accepts n − 1, at most 1 s off.
3. The next level is one `<object>` per candidate; a style query on the field shows one as soon as it is done.

Known values travel down as
the object's size (width 900 + packed date, height 298 + hour·60 + minute), read as `100vw` / `100vh`. The last
level counts on from its probes with an animation. The second level's candidates run 01–99, so a minute that ends
during the narrowing still reads right (seen live: the minute level read 03, the second level 60).

Things that bit:

- **Container units seem to skip a container that hasn't been laid out yet** (ENGINE_NOTES 103). The probe row's
  gate opened for one style pass before its reader's first layout, and the probes were fetched at once, before
  their dictionaries existed. A document fetches a URL once, so they stayed failed. A beacon (`background-image:
  if(style(--rdy: 1): url(/zz/rdy1) …)`) caught the pass that frame samples missed. Only the outer reader's size
  fits what the gate read, and giving each reader its own height (1, 2, 3 px, its values counting only when
  `100cqh` is that height) fixed it. Not yet isolated: a possible Chrome bug, no MRE.
- An `<img>` loads even inside `display: none`; the sentinel is `loading="lazy"` so that it waits for its gate.
- CSS `url()` resolves against the stylesheet, so the levels' CSS is inline.
- A keyframe can't animate `display` from `none`, and a `display: none` element runs no animation. Gates animate a
  registered `--go` on an always-shown ancestor, and the child reads `display: if(style(--go: 1): …)`.
- Each candidate's gate is its own `@keyframes` name. One shared name doesn't restart its delay when the matching
  rule changes.

Open, not checked:

- **Cloudflare**: several placeholders in one header value (`Expires: :dd,:mo,:y,:hh::mi::c`, with `::` between
  them), and whether it adds a `Cache-Control` that overrides `Expires`. Paint already relies on one placeholder per
  value. A preview deploy would settle it.
- **Network errors**: a pair that both fail for a network error (not a boundary) leaves its level waiting. A
  second row of pairs after a timeout would cover it, as paint's retry row does. Not seen in local runs.
- **Write order**: the sentinel relies on Chrome finishing dictionary writes in order. True in every run here; a
  machine with a different disk could break it.
- **Speed on disk**: each level waits for its writes, ~0.5–1.5 s here. Fewer levels with more candidates each would
  trade fewer waits for bigger ones.
- **Budget**: ~200 dictionaries per visit, against Chrome's 500 per top-level site.
- **Time zone**: the result is UTC. A no-script page can't learn the visitor's zone (the picker route gives local time).
- **js-minus-js**: a `Date.now()` would need the result in the page's registers. That means bringing it up from the
  innermost object (a fragment scroll, ARCHITECTURE §3.8, or a responsive iframe, ENGINE_NOTES 51), or the picker's
  reader as a register.
