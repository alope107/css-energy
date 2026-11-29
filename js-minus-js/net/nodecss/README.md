# node.css

js-minus-js's network with no gateway. An unmodified headless Chrome serves the page and answers every `fetch()` and
`read()`. CSS in pages it runs routes each request, keeps the state, forwards `http(s)` URLs to the internet and reads
the answers back, of any length up to the limits below: URLs up to 960 bytes, answers up to 128 KiB, read exactly
byte for byte (UTF-8 included) except for some line breaks. The only process is the browser: stock Chrome flags plus an
unpacked extension with no script in it (declarative rules, a stylesheet and two fonts). No JavaScript runs anywhere,
client or server.

```
make page nodecss                        # build/nodecss/: the page (gen_css.py NODECSS=1) and the server, for port 9471
NOSANDBOX=1 build/nodecss/run.sh         # the server (NOSANDBOX in containers without user namespaces)
# open http://127.0.0.1:9471/devtools/js_in_css.svg in Chrome, then run e.g. (~75 s: GitHub's zen of the moment)
#   var st = fetch("https://api.github.com/zen"), s = "", c = read();
#   while (c >= 0) { s += String.fromCharCode(c); c = read(); }
#   console.log(st); console.log(s);
make l5-nodecss                          # the network programs on the page against node.css (~15 min; tests/{forward,json,utf8,long}.js need the internet)
```

`run.sh` is one command:

```
chromium --headless=new --user-data-dir=<tmp> --remote-debugging-port=9471 \
  --custom-devtools-frontend=file://<dir>/ --enable-logging --log-file=<dir>/log.css --log-level=0 \
  --load-extension=<dir>/ext --disable-extensions-except=<dir>/ext \
  --disable-site-isolation-trials --isolate-origins=http://localhost:9471 \
  --disable-features=LocalNetworkAccessChecks,PrivateNetworkAccessSendPreflights,BlockInsecurePrivateNetworkRequests \
  --disable-background-networking --disable-component-update --no-first-run \
  http://localhost:9471/devtools/host0.html
```

`--disable-site-isolation-trials` keeps a forwarded answer in the fetch chain's process: out of process, a frame
nested past ~200 deep (a URL past ~200 bytes) never loads (ENGINE_NOTES 107). The host and its ticker are at
`localhost`, which `--isolate-origins` gives a process of its own, and the chain and the answers at `127.0.0.1`: the
ticker's loads (~38 ms each, back to back) would otherwise hold up the reader's steps.

## How it works

```
 page (user's Chrome)              node.css (headless Chrome)                                   the internet
 ─────────────────────             ──────────────────────────────────────────────────────────   ─────────────
 modem iframes ──request──▶ log.css ◀──reads── ticker (server.css) ──signal──▶ host
   ▲ (static docs,         (Chrome's        writes the answer,                 └─ fetch chain: a frame per URL byte,
   │  poll each second)     own log)        state, commit                         each adds it to a query ─▶ https://api/…
   └───────answers──────────  ▲                                                                       │
                              └───── reader.css, injected into the answer: its text's line heights,  ◀┘
                                     a window of 32 characters at a time, the one the ticker asks for
```

**The server's files.** With `--custom-devtools-frontend=file://<dir>/`, Chrome's DevTools server answers
`/devtools/<path>` with `<dir>/<path>`, read from disk at each request (`devtools_http_handler.cc`, `debug_frontend_dir_`).
The MIME type comes from the extension: `.html .css .js .mjs .png .gif .json .svg .avif`. Anything else is
`text/plain`, and Chrome then writes `LOG(ERROR) GetMimeType doesn't know mime type for: <name>` to its log. The page is
XHTML (its chains nest ~2,000 deep), so it is served as `js_in_css.svg`: an XML type, and Chrome builds the same HTML
elements from it (ENGINE_NOTES 95).

**The log is a stylesheet.** `--log-file=<dir>/log.css` puts Chrome's log among the files. Any page, from any origin,
can append a line to it by requesting a URL, and read it back by loading it as CSS. A request for `./')];--qh:37;.q`
writes:

```
[pid:tid:1106/194618.655897:ERROR:content/browser/devtools/devtools_http_handler.cc:455] GetMimeType doesn't know mime type for: ')];--qh:37;.q text/plain will be returned
```

In CSS, the apostrophe of "doesn't" opens a string, and the request's own `'` closes it. `)]` close any bracket a stray
log line left open, and `;--qh:37;` is a declaration. The block it sits in is opened by the ticker's documents. Their URL
ends in `?}{}html{`, and a CSP violation (an image the page's policy blocks) logs a console message whose
`source: <url>` keeps the query's braces raw (ENGINE_NOTES 93). So after Chrome's startup noise the log reads as
`…junk… {} html { …junk…; --qh: 37; …junk…; --kl: 12; …`. The cascade keeps each field's last value, so the log is a
key-value store with last-write-wins semantics. Chrome truncates it at start, and the ticker's first load writes the `{`
back (once: `live` records it).

**Fields** (registered `<integer>`s on `html`, but the URL's bytes, which stay tokens):

| Writer | Fields |
|---|---|
| the page (modem 0) | `qh` = 2 H + seq, `ql` = L: the request K = 1024 H + L = 1 + the NET word, seq its bit 0 |
| the ticker, slot t (0, 1) | `<f><t>d<i>`, digit i of `un` `rt` `bp` `bl` `cn` `fg`: the URL's length, the route, the body position and length, the counter, the fetch generation (base 32, 128 or one digit: a word mostly rewrites the low one); `k<t>d<i>`: the K the slot was written for (base 32); `n<t>`: its counter, mod 3 |
| the ticker, URL bytes | `u<i>h`, `u<i>l`: byte i of the URL is 16 h + l, i < 960 |
| the ticker, answers | `st`: status + 1 of the last GET; `ab<k>`: READ byte k + 1 (0 = none) |
| the ticker, forwarding | `fl0`, `fl1`: the URL's length for the fetch chain (base 32); `hdone`, `rw` cleared to 0 before a fetch; `rr`: the retry bit of the reader's window |
| the reader | `rc<j>`: the height of the answer's first 32 w + j lines, mod 258, + 258 × the tag; `rw` = 1 + the window signal mod 128 once it has read the window |
| the chain | `hdone`: 2 when the answer didn't load |
| the ticker, commit | `kh`, `kl`: the K it answered; `live`: the block is open |

**The ticker** (`s0.html` ↔ `s1.html`, `server.css`) is a document that reloads itself (`<meta http-equiv=refresh
content=0>`, ~14 ms). Each load reads the log, computes in CSS, and writes by requesting the URLs that
`background-image: if()` picks, for the fields whose value in the log differs. A word takes two phases:

1. The answer and the new state go into slot t, the older of the two, and the last word's state stays in the other
   one, so redoing this phase writes the same lines. The newer slot is the one whose counter `n<t>` is the other's + 1
   (mod 3), written only once the slot's K `k<t>d<i>` is all in the log. A word that finds its K in the newer slot is
   already under way there. The word's seq bit doesn't pick the slot: when a program is stopped partway, the next one's
   first word can have the same seq as the word it left unfinished, and the slot it named held the state from two words
   back: the old URL, which the new one's bytes extended, and an old fetch generation, whose frame still held the old
   answer.
2. A later load that finds every one of those lines in the log writes the commit, `kh` and `kl`.

A modem trusts the answers only when `kh, kl` equal its own request, so it never reads half a word. Both request
lines carry `seq`, so the ticker never acts on half a request. The log comes in through an `@import` at the top of each
document's one sheet: a document computes style once before its linked sheets load, and would send the requests an
empty log implies (ENGINE_NOTES 94).

**The modems** (`nm<i>a.html` ↔ `nm<i>b.html` beside the page, `modem.css`) are the page's two NET modem iframes
(ARCHITECTURE §3.8), made static. Each reloads every second and reads its height (`100vh − NW` = K). Modem 0 sends K
when the log doesn't have it yet. Each puts `#t` at its two parts' answers, `R = valid + 2 seq + 4 answer`, and the
load's fragment scroll hands them to the page. The page's CPU is unchanged: only the iframes' `src` differs, and NET
waits 60 s instead of 20 (`NODECSS=1`).

### Forwarding

CSS can't build a URL: `url()` takes no `var()`, Chrome 153 has no `src()`, and typed `attr()` refuses `<url>`. HTML can
grow one, though: a relative URL resolves against the document's own. `#…` keeps the document's path and query, so a
frame whose object asks for `#.<byte>` asks for its own URL plus a fragment, which the extension's rule then moves into
the query. A GET of an `http:` or `https:` URL goes through these steps:

1. **The start.** The ticker writes `hdone: 0` and `rw: 0`, then (once the log shows them) the new generation `fg` and
   the URL's length `fl`. While the fetch and the READs of its answer run, it puts `#t` at 100 px × (generation + 1)
   across and 100 px × the window signal R down.
2. **The host** (`host0.html` ↔ `host1.html` at `localhost`, the tab Chrome starts with) holds the ticker in a 100 px
   `overflow: hidden` slot. The ticker's load scrolls the slot to `#t` (a same-origin fragment scroll), and two scroll
   timelines give `--sig` and `--win`. The host then shows fetch object `sig − 1`: a fresh `<object>` per generation,
   because a shown-again object doesn't reload (ENGINE_NOTES 98). It is 100 px wide and 100 + `win` px tall.
3. **The fetch chain** is one document, `x.html`, nested a frame per URL byte. An instance reads its depth d from its
   viewport, which is 100 + d px wide (every object is 1 px wider than its document). It shows the object for byte d of
   the URL, `data="#.<byte>"`, and a `declarativeNetRequest` rule (`ext/rules.json`: JSON, no script) redirects
   `x.html?u=<s>#.<byte>` to `x.html?u=<s><byte>`, so the frame at depth d is `x.html?u=` + the URL's first d bytes
   (ENGINE_NOTES 100). A byte goes in raw where a fragment and a query both keep it raw, else as the percent escape
   Chrome sends anyway (`'` ends up `%27`). At the URL's length, or at a `#`, it shows `#end`, which a second rule
   redirects to `<s>`, the URL. Every object is as tall as its document, so the host's `win` reaches the answer.
4. **The answer** comes back readable: another rule sets `Content-Type: text/plain; charset=windows-1252`, which decodes
   each byte to one character (UTF-8 included: `é` is the two characters `Ã©`), and removes `X-Frame-Options`, CSP,
   `Content-Disposition` and COEP/CORP. If the chain's last object fails to load (no such host, too many redirects), it
   shows its fallback, which writes `hdone: 2`, and the GET fails: `fetch` returns −1.
5. **The reader** (`ext/reader.css`, the extension's content script, injected into every frame not on 127.0.0.1, with
   its fonts `ext/g.ttf` and `ext/e.ttf`) reads the answer's text, which Chrome shows as one `<pre>`, a window of 32
   characters at a time (ENGINE_NOTES 99, 102–106):
   - `word-break: break-all; line-break: anywhere`, 1 px wide: one character per line, spaces included.
   - A `@font-face` per byte (`unicode-range`: the character windows-1252 decodes it to; `g.ttf` has a blank glyph for
     each, so none falls back to another font) with `ascent-override: <byte + 2>%` at 100 px: the line is byte + 2 px
     tall. The strut's face (the first one whose range has U+0020) is `e.ttf`, which has no glyphs: an empty line is
     1 px, and the space itself falls through to its own face.
   - The window: the frame's height − 100 is R = 4 w + 2 retry + (generation mod 2). One animation counts the steps
     j = 0 … 32, 80 ms each: `-webkit-line-clamp: 32 w + j`, so the `<pre>` is as tall as its first 32 w + j lines.
   - `<head>`, shown and absolutely positioned, is as wide as the `<pre>` is tall and as tall as the `<pre>` is wide
     (`anchor-size()`), and is a container. In the second half of each step its `::before` (steps 0 … 16) and `::after`
     (17 … 32) read that (`100cqi`) and write `rc<j>` = height mod 258 + 258 × tag, tag = 1 + (w mod 2) +
     2 (generation mod 2), to `http://127.0.0.1:<port>/devtools/')];--rc<j>:…`. The `<pre>`'s width is 1 px +
     (k mod 16) / 64 px, which the container's height hands back (`100cqb`): a write happens only once the layout has
     the step's line. Chrome blocks a public page's requests to loopback unless `LocalNetworkAccessChecks` is off.
   - After the last step it writes `rw` = 1 + R mod 128.
6. **The answer's bytes.** The ticker reads byte k of the window as the difference of two heights, mod 258: 0 is the
   end, 1 an empty line (`\n`), else the byte + 2. It answers a GET 200 once window 0 has passed (`rw` and every `rc<j>`
   carry the window's tag), and a READ of bytes 32 w … 32 w + 31 once window w has: the READ's word asks for it, the
   chain's height carries it, the reader restarts. A value that a skipped step left untagged (a slow frame) makes the
   ticker flip `rr` once `rw` says the attempt is over, which restarts the reader on the same window.

### Routes

The routes, the bodies and the state are CSS in `server.css`, written by `build.py`:

| URL | Answer |
|---|---|
| `http://…`, `https://…` | forwarded: 200 and the answer's bytes (Limits: some line breaks are lost), or −1 if it doesn't load |
| `""`, `/`, `index.txt` | 200, a line saying where it came from |
| a file given to `build.py` (`tests/net/*`), with or without `/` | 200, its bytes, compiled into the server's CSS |
| `/echo/<text>`, `echo/<text>` | 200, `<text>` (the URL bytes stay in the log after the GET) |
| `/count`, `count` | 200, a counter every GET of it increments (mod 1,000), kept in the log across pages and runs |
| anything else | 404, empty |

## Measurements

`RERUN=1 make l5-nodecss` (one page, one node.css, `ui_seq.js`), with other sessions' work alongside; the gateway
column is BENCHMARKS §23's `make l5-net`. Time to HALT includes ~2.5–7 s of compiling.

| Program | Gateway | node.css |
|---|---|---|
| net_fetch | 7.8 s | 15.5 s |
| net_long | 14.9 s | 29.9 s |
| net_number | 7.4 s | 13.8 s |
| net_status | 15.1 s | 35.2 s |
| forward (`https://httpbin.org/base64/…`, 39 URL bytes, 8 back) | — | 42.7 s (48.6 s with the path chain) |
| json (`https://httpbin.org/json`, 408 bytes back) | — | 155 s |
| utf8 (99 URL bytes, 54 back with `é` and `€`) | — | 126 s |
| long (331 URL bytes, 228 back) | — | 552 s |

- **A word** (log timestamps, 448 words). The server's share, from a request's two lines to its commit, is a median
  108 ms: the ticker loads every 38 ms and a word takes two loads and the log's round trips. The client's share, from
  a commit to the next request, is a median 1.31 s. The modems poll once a second, and the page needs both to have
  reloaded after the commit. The gateway holds each modem's next load until the answer is ready, but a static file
  can't be held. A reload costs the CPU page two forced style updates (ENGINE_NOTES 63), and meta refresh counts
  whole seconds (ENGINE_NOTES 96).
- **A forwarded GET**, from its start to window 0 read: 7.0 s at 39 URL bytes, 17.7 s at 99, 62.2 s at 331 (the
  chain's frames). A failed one takes ~1.5 s.
- **A window** (32 bytes) is an attempt of 33 steps; the run's 24 windows took 27 attempts.
- **The log** grew 1.8 MB over the run, and every load reads all of it.

## Limits

- **One page at a time.** The log is one key space, while the gateway gives each page's modems a group. A second page
  would read the first's answers.
- **Forwarded answers** are the bytes Chrome decodes as windows-1252, so every byte comes back as it was (UTF-8
  included), with these exceptions, all from how Chrome lays text out (ENGINE_NOTES 102):
  - A line break that ends a line with text on it is lost: the reader's lines are characters, and Chrome puts a
    newline at the end of the line before it, which it doesn't make taller. A line break after a line break (an empty
    line) reads as one `\n`. So pretty-printed JSON comes back as the same JSON without its line breaks (they're
    whitespace there), and `a\n\nb` reads as `a\nb`.
  - A tab reads as `\n`: its line has the strut's height, as an empty line does.
  - CR LF and a lone CR read as LF (the HTML parser normalizes them before CSS sees the text), and a NUL as 0.
  - The status is 200 whenever the answer loaded (the reader can't see the code); a 404 page reads as its body. GET
    only, no headers, no cookies of the user's.
- **Sizes.** URLs up to 960 bytes (`UMAX=`; a longer one stops growing, so it matches no route: 404, or a fetch of the
  cut URL). The fetch chain is a frame per byte and Chrome allows 1,000 frames in a page (`Page::kMaxNumberOfFrames`),
  so a single fetch can't go much further. A `#` ends the URL (the fragment isn't sent). Answers up to 128 KiB (4,096
  windows the host can signal); static bodies up to 4,096 bytes; the counter wraps at 1,000.
- **Time.** A URL costs ~0.7 s a byte to send (2 bytes a word). Its fetch chain costs more the longer it is, as every
  new frame walks the frames above it (ENGINE_NOTES 100, 108): ~3 s for 39 bytes, ~50 s for 331, several minutes
  near 960. An answer costs ~0.17 s a byte (8 bytes a word) plus a window per 32 bytes, which the page waits for:
  33 steps of 80 ms + 0.75 ms per frame above the answer (its frames come that much slower), ~3.3 s behind a short
  URL, ~11 s behind a 331-byte one, more when a slow frame skips a step and the window is read again. Chrome lays the
  answer's text out again at every step, at a cost that grows with the square of its longest line's length
  (`ShapeResultView`, ENGINE_NOTES 104): ~10 ms at 2,000 characters on one line, ~120 ms at 8,000 (a step then takes
  longer than its 80 ms, so the reader retries windows), ~750 ms at 20,000. Lines a newline ends are separate:
  pretty-printed JSON reads fast at any size. NET waits 590 s per word on this page (60 s before), on a clock of its
  own (`--tn`, 60 a second), which a GET's chain and first window must fit in.
- **Recycling.** Each forwarded GET's frames (one per URL byte, and the answer) stay in the host's frame tree, against
  Chrome's 1,000 per page, so the host reloads every 10 minutes. The fetches of those 10 minutes share the 1,000: past
  them a fetch fails (−1). A fetch running at the reload starts again: the ticker still signals it, and the reader reads
  the window the ticker wants (the URL is fetched again).
- **An interrupted fetch** (Edit during its URL words) leaves URL bytes in the log, so the next fetch's URL starts with
  them, as the gateway's does. Edit during its GET or its READs is fine: the next fetch starts clean (the ticker's slot
  tags, How it works).
- **The page's own time.** Building the answer into one string with `s += String.fromCharCode(c)` copies the string at
  every character, and the collector copies it again, so it costs the square of the length: fine for a zen line (~40
  bytes), over an hour for httpbin's 408-byte JSON, whose fetch and reads take 2.5 minutes. Use each byte as it
  comes (`putc(c)`, a count, a checksum, the slice you want).
- **The port is the browser's remote control.** Anyone who can reach it can drive Chrome over the DevTools protocol.
  Chrome binds it to 127.0.0.1, and it answers only `Host: <IP>` or `localhost` (others get 500). With
  `LocalNetworkAccessChecks` off, a page Chrome loads (the APIs it forwards to included) can also make requests to
  the port: it could write to the log. Keep it local, like the gateway, and forward to sites you trust. With site isolation
  off (`--disable-site-isolation-trials`), the pages it forwards to run in the same process as node.css's own
  documents.

## The exploration: what else could a stock browser serve and forward with?

Checked in Chrome 153's source and, where marked, by a probe (2026-11-06).

| Route | Verdict |
|---|---|
| **`--custom-devtools-frontend=file://` + `--remote-debugging-port`** | **Used.** Serves a directory, re-read per request; symlinks are followed. A missing file is an empty 200; `..` paths come back empty (`ReadFileToString` refuses them). Probed. |
| **`--enable-logging --log-file` + `--log-level=0`** | **Used.** Request names (GetMimeType) and console messages (`LogJsConsoleMessages`, on by default on desktop) are logged raw, flushed per line; the file is truncated at start. Probed. |
| **An extension with no script: `declarativeNetRequest` + `content_scripts.css`** | **Used** (`--load-extension`, which Chromium and Chrome for Testing keep; branded Chrome dropped it in 137). Regex redirects chain and build URLs; header rules make any answer framable `text/plain`; injected CSS runs in any origin. Probed. |
| **A fragment, moved into the query by a rule** | **Used** (since 2026-11-28). `data="#.<byte>"` asks for the document's own URL plus a fragment; Chrome lets a frame load its own URL once more (it blocks only a URL two ancestors share), the rule sees the fragment and appends it to the query, so a URL grows a byte a frame without bound. Probed. |
| Relative URLs + symlinks | Used until 2026-11-28: a document's path grows by a component (two bytes) per nested `<object>` through symlinks to `.`, but Linux follows at most 40 symlinks in a path (`ELOOP`), so 80 bytes. Probed. |
| The URL's userinfo (`http://<state>@127.0.0.1/…`) | Kept by relative URLs, but a subframe whose URL has credentials loads only when its parent's has the same ones (`NavigationRequest::CheckCredentialedSubresource`), so a chain can't change them. Source. |
| The host (`<state>.localhost`) | DevTools answers any `*.localhost` Host, but a host is lowercased and limited in characters: the state can't hold a URL's bytes. Source. |
| The answer decoded as UTF-16 | No character for a newline (bytes pair up), but an odd-length answer loses its last byte and a surrogate code unit (Arabic text's lead bytes) reads as U+FFFD. |
| Newlines in the one-character-per-line layout | None found: every `white-space-collapse`, `line-break`, `text-indent: each-line` and `text-transform` combination keeps a newline on the line of the character before it, and its box takes the strut's font. Probed (ENGINE_NOTES 102). |
| Per-glyph metrics in one font (vertical text) | A column is as wide as the font's metrics, not the glyph's: per-character heights need a face per character, hence a shaping run per character (ENGINE_NOTES 104). Probed. |
| **Line heights per character, line-clamp, anchor-size, container units** | **Used.** Reads arbitrary text into CSS values, in a document CSS can't otherwise measure. GSUB fonts (the editor's scan) count columns only within HarfBuzz's 64-glyph context. `@font-face` `unicode-range` loading gives a text's character set, not its order. Probed. |
| DevTools `/json/list`, `/json/version` | JSON. As CSS, its leading `[` makes one prelude that never meets a top-level `{`, so nothing applies, and its strings can't be escaped from. |
| DevTools `/json/new?url` | PUT only: GET gets 405 ("Using unsafe HTTP verb GET"). Probed. Forms can't PUT. |
| DevTools `/json/activate/<id>`, `/json/close/<id>` | Answer GET (probed), but target ids are unguessable tokens. |
| DevTools WebSocket (CDP), `--remote-debugging-pipe` | Need a client that speaks the protocol: script. |
| `--dump-dom`, `--screenshot`, `--print-to-pdf` | One-shot per process, so a server would need inetd/CGI glue. CSS can't change the DOM `--dump-dom` prints, and a client can't read pixels. |
| `--log-net-log` | Records the browser's own requests, as JSON, whose strings can't open a CSS block. |
| `--disable-web-security` | Lifts same-origin checks, but makes no URL computable and no cross-origin text measurable. Not needed: the reader runs inside the answer. |
| The log served as HTML (a seed tag in a console message) | Every quote kind occurs in the log's own lines, so an attribute value can't span the lines the data is in. |
| XSLT | Builds URLs from data, but reads only XML (`document()`), and the log isn't. |
| Firefox (remote agent, `--start-debugger-server`, `userContent.css`), Safari (safaridriver), WebKitGTK (`WEBKIT_INSPECTOR_HTTP_SERVER`) | Their listeners serve the automation or inspector protocols, not a directory. Not probed. |
