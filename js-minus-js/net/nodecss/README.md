# node.css

js-minus-js's network with no gateway. An unmodified headless Chrome serves the page and answers every `fetch()` and
`read()`. CSS in pages it runs routes each request, keeps the state, forwards `http(s)` URLs to the internet and reads
the answers back. The only process is the browser: stock Chrome flags plus an unpacked extension with no script in
it (declarative rules and a stylesheet). No JavaScript runs anywhere, client or server.

```
make page nodecss                        # build/nodecss/: the page (gen_css.py NODECSS=1) and the server, for port 9471
NOSANDBOX=1 build/nodecss/run.sh         # the server (NOSANDBOX in containers without user namespaces)
# open http://127.0.0.1:9471/devtools/js_in_css.svg in Chrome, then run e.g. (~75 s: GitHub's zen of the moment)
#   var st = fetch("https://api.github.com/zen"), s = "", c = read();
#   while (c >= 0) { s += String.fromCharCode(c); c = read(); }
#   console.log(st); console.log(s);
make l5-nodecss                          # the network programs on the page against node.css (~5 min; forward.js needs the internet)
```

`run.sh` is one command:

```
chromium --headless=new --user-data-dir=<tmp> --remote-debugging-port=9471 \
  --custom-devtools-frontend=file://<dir>/ --enable-logging --log-file=<dir>/log.css --log-level=0 \
  --load-extension=<dir>/ext --disable-extensions-except=<dir>/ext \
  --disable-features=LocalNetworkAccessChecks,PrivateNetworkAccessSendPreflights,BlockInsecurePrivateNetworkRequests \
  --disable-background-networking --disable-component-update --no-first-run \
  http://127.0.0.1:9471/devtools/host0.html
```

## How it works

```
 page (user's Chrome)              node.css (headless Chrome)                                   the internet
 ─────────────────────             ──────────────────────────────────────────────────────────   ─────────────
 modem iframes ──request──▶ log.css ◀──reads── ticker (server.css) ──signal──▶ host
   ▲ (static docs,         (Chrome's        writes the answer,                 └─ fetch chain: a path of the URL's
   │  poll each second)     own log)        state, commit                         bytes ─▶ ext rules ─▶ https://api/…
   └───────answers──────────  ▲                                                                       │
                              └────────── reader.css, injected into the answer: its text's line heights ◀┘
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

**Fields** (registered `<integer>`s on `html`):

| Writer | Fields |
|---|---|
| the page (modem 0) | `qh` = 2 H + seq, `ql` = L: the request K = 1024 H + L = 1 + the NET word, seq its bit 0 |
| the ticker, slot `seq` | `un` `rt` `bp` `bl` `cn` `fg` + 0 or 1: the URL's length, the route, the body position and length, the counter, the fetch generation |
| the ticker, answers | `u<i>`: URL byte i; `st`: status + 1 of the last GET; `ab<k>`: READ byte k + 1 (0 = none) |
| the ticker, forwarding | `fl`: the URL's length for the fetch chain; `hdone` cleared to 0 before a fetch |
| the reader | `h<k>a/b/c`: three base-32 digits of the height of the answer's first k lines; `hdone`: 1 read, 2 the load failed |
| the ticker, commit | `kh`, `kl`: the K it answered; `live`: the block is open |

**The ticker** (`s0.html` ↔ `s1.html`, `server.css`) is a document that reloads itself (`<meta http-equiv=refresh
content=0>`, ~14 ms). Each load reads the log, computes in CSS, and writes by requesting the URLs that
`background-image: if()` picks, for the fields whose value in the log differs. A word takes two phases:

1. The answer and the new state go into slot `seq`. The last word's state is in the other slot, so redoing this
   phase writes the same lines.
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
grow one, though: a relative URL resolves against the document's own path. A GET of an `http:` or `https:` URL goes
through these steps:

1. **The start.** The ticker writes `hdone: 0`, then (once the log shows it) the new generation `fg` and the URL's
   length `fl`. While the fetch runs, it puts `#t` at 100 px × (generation + 1).
2. **The host** (`host0.html` ↔ `host1.html`, the tab Chrome starts with) holds the ticker in a 100 px
   `overflow: hidden` slot. The ticker's load scrolls the slot to `#t` (a same-origin fragment scroll), and a scroll
   timeline gives `--sig`. The host then shows fetch object `sig − 1`: a fresh `<object>` per generation, because a
   shown-again object doesn't reload (ENGINE_NOTES 98).
3. **The fetch chain** (`acc/`) spells the URL as a path, two bytes per level. Document `A<k>` has an `<object>` per
   possible byte 2k (`data="B<k>_<c>.html"`), and `B<k>_<c>` one per byte 2k + 1 (`data="./<c c2>/A<k+1>.html"`). Each
   imports the log and shows only the object for the byte it has; a `display: none` object never loads (ENGINE_NOTES
   98). `acc/` holds a symlink to `.` for every one- and two-byte component (9,120), so
   `acc/ht/tp/s:/~s~s/…/A9.html` is `acc/A9.html` to the DevTools server, while the document's URL keeps the path. A
   component is a URL byte as it goes into a path: `/` `?` become `~s` `~q`, `~` becomes `%7E`, others the percent
   escape Chrome sends anyway. At the URL's end the chain shows `go.html`.
4. **The extension's rules** (`ext/rules.json`, `declarativeNetRequest`: JSON, no script) redirect
   `…/acc/<components>/go.html`. Regex substitutions merge up to 8 components a hop, then move the result into
   `/devtools/fwd?u=…`, decode up to 4 escapes of a kind a hop, and redirect to the URL (ENGINE_NOTES 97). A typical
   URL takes 3–6 hops of Chrome's 20. Another rule makes the answer readable: `Content-Type: text/plain`, and no
   `X-Frame-Options`, CSP, `Content-Disposition` or COEP/CORP.
5. **The reader** (`ext/reader.css`, the extension's content script, injected into every frame not on 127.0.0.1)
   reads the answer's text, which Chrome shows as one `<pre>`, into CSS (ENGINE_NOTES 99):
   - `word-break: break-all; line-break: anywhere`, 1 px wide: one character per line, spaces included.
   - A `@font-face` per character (`unicode-range`) with `ascent-override: <code − 30>%` at 100 px: each line is
     (code − 30) px tall.
   - `-webkit-line-clamp: k`, with k counting from 1 to 200, 50 ms a step: the `<pre>` is as tall as its first k lines.
   - `<head>`, shown and absolutely positioned, is as wide as the `<pre>` is tall (`anchor-size()`), and is a container.
     Its `::before` reads that (`100cqi`) and writes it to the log, `http://127.0.0.1:<port>/devtools/')];--h<k>a:…`,
     three base-32 digits. Chrome blocks a public page's requests to loopback unless `LocalNetworkAccessChecks` is off.
   - After the last step it writes `hdone: 1`.
6. **The answer.** The ticker reads byte i as the difference of two heights, plus 30, and the length as the number of
   steps that grew. It answers the GET 200 with that body and commits. If the chain's last object fails to load (no
   such host, too many hops), the object shows its fallback, which writes `hdone: 2`, and the GET fails: `fetch`
   returns −1.

### Routes

The routes, the bodies and the state are CSS in `server.css`, written by `build.py`:

| URL | Answer |
|---|---|
| `http://…`, `https://…` | forwarded: 200 and the first 200 characters of the answer's text (newlines dropped, bytes outside ASCII read as `?`), or −1 if it doesn't load |
| `""`, `/`, `index.txt` | 200, a line saying where it came from |
| a file given to `build.py` (`tests/net/*`), with or without `/` | 200, its bytes, compiled into the server's CSS |
| `/echo/<text>`, `echo/<text>` | 200, `<text>` (the URL bytes stay in the log after the GET) |
| `/count`, `count` | 200, a counter every GET of it increments (mod 1,000), kept in the log across pages and runs |
| anything else | 404, empty |

## Measurements

The same page and harness (`ui_seq.js`, one browser). Each program ran once with node.css and once with the gateway
(`make l5-net`), back to back, not interleaved, with other sessions' work alongside. Time to HALT includes ~2.5–3.5 s
of compiling.

| Program | Gateway | node.css |
|---|---|---|
| net_fetch | 7.8 s | 14.5 s |
| net_long | 14.9 s | 29.1 s |
| net_number | 7.4 s | 14.8 s |
| net_status | 15.1 s | 35.6 s |
| forward (`https://httpbin.org/base64/…`, 39 URL bytes, 8 back) | — | 48.6 s |

- **A word** (log timestamps, 106 words). The server's share, from a request's two lines to its commit, is a median
  68 ms (max 101). The client's share, from a commit to the next request, is a median 1.37 s. The modems poll once a
  second, and the page needs both to have reloaded after the commit. The gateway holds each modem's next load until
  the answer is ready, but a static file can't be held. A reload costs the CPU page two forced style updates
  (ENGINE_NOTES 63), and meta refresh counts whole seconds (ENGINE_NOTES 96).
- **A forwarded GET** takes ~13 s on the server: 2.9 s from its start to the reader's first line (the chain's ~40
  loads and the answer's), then the reader's 10 s (200 steps of 50 ms; it always takes all of them). A failed one
  takes 0.9 s.
- **The log** grows ~1.6 KB a word and ~110 KB a forwarded GET, and every load reads all of it.

## Limits

- **One page at a time.** The log is one key space, while the gateway gives each page's modems a group. A second page
  would read the first's answers.
- **Forwarded answers** are the text Chrome shows for them: ≤ 200 characters, no newlines, non-ASCII as `?`. The status
  is 200 whenever the answer loaded (the reader can't see the code); a 404 page reads as its body. GET only, no
  headers, no cookies of the user's.
- **Sizes.** URLs are cut at 48 bytes (then 404, or a fetch of the cut URL), static bodies are ≤ 240 bytes, and the
  counter wraps at 1,000. The chain could take 80 (Linux follows at most 40 symlinks in a path).
- **Recycling.** Each forwarded GET's frames stay in the host's frame tree, against Chrome's 1,000 per page, so the host
  reloads every 10 minutes. A fetch running then starts again.
- **An interrupted fetch** (Edit during its URL words) leaves URL bytes in the log, so the next fetch's URL starts with
  them.
- **The port is the browser's remote control.** Anyone who can reach it can drive Chrome over the DevTools protocol.
  Chrome binds it to 127.0.0.1, and it answers only `Host: <IP>` or `localhost` (others get 500). With
  `LocalNetworkAccessChecks` off, a page Chrome loads (the APIs it forwards to included) can also make requests to
  the port: it could write to the log. Keep it local, like the gateway, and forward to sites you trust.

## The exploration: what else could a stock browser serve and forward with?

Checked in Chrome 153's source and, where marked, by a probe (2026-11-06).

| Route | Verdict |
|---|---|
| **`--custom-devtools-frontend=file://` + `--remote-debugging-port`** | **Used.** Serves a directory, re-read per request; symlinks are followed. A missing file is an empty 200; `..` paths come back empty (`ReadFileToString` refuses them). Probed. |
| **`--enable-logging --log-file` + `--log-level=0`** | **Used.** Request names (GetMimeType) and console messages (`LogJsConsoleMessages`, on by default on desktop) are logged raw, flushed per line; the file is truncated at start. Probed. |
| **An extension with no script: `declarativeNetRequest` + `content_scripts.css`** | **Used** (`--load-extension`, which Chromium and Chrome for Testing keep; branded Chrome dropped it in 137). Regex redirects chain and build URLs; header rules make any answer framable `text/plain`; injected CSS runs in any origin. Probed. |
| **Relative URLs + symlinks** | **Used.** A document's path grows by one component per nested `<object>`; the only way found to compose a URL from data without script. |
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
