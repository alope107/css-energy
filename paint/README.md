# Dictionary Paint

A 24×20, 16-colour canvas in **HTML and CSS**, with no JavaScript in the page, whose pixels are stored in Chrome's
compression-dictionary store. Click or drag to paint, with a mouse or a finger; a cell shows its colour at once and a
spinner until it is stored; unpainted cells are checkered. The picture survives reloads and browser restarts. Chrome only. Hosting is static files plus Cloudflare-style `_headers` and
`_redirects`; nothing on the server looks at a request.

Every cell is one shared-dictionary entry, and its colour is which of 16 dictionary files it holds. Writing is
loading a file that a response header marks `Use-As-Dictionary`. Reading is up to 16 probe images, each compressed
against one of the 16 dictionaries: only the probe that matches the stored dictionary decodes, and its width tells
CSS the value. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Live: https://paint.auberon.workers.dev/ (pushing to `main` deploys `site/`, `../deploy/README.md`).

## Quick start

```bash
node serve.js site                    # http://localhost:8080/, applying site/_headers and site/_redirects
npm install                           # test tools only: Playwright
make test                             # self-test site against simulated host faults, then mouse, finger and lost-write tests
pip install -r requirements.txt       # zstandard, only to rebuild
python3 build.py 24 20                # W H (at most 490 cells) -> site/, keeping the existing dictionaries
make build-16                         # a 16x16 canvas that fills the window -> build/site-16/, not deployed
```

`http://localhost` is a secure context, so dictionaries work without HTTPS. For HTTP/2 the certificate must be
trusted (`mkcert localhost`, then `node serve.js site 8443 --cert localhost.pem --key localhost-key.pem`): with a
self-signed one Chrome stops caching and no dictionary registers.

**Keep `site/d/*.png` across deploys:** visitors' browsers hold those exact bytes, and new ones make every stored
canvas read as blank.

## Host self-test

Before using a new host, deploy `selftest/site/` there, open it in a fresh Chrome profile, reload once, and follow
test D's four-page chain:

| Test | Checks | If it fails |
|---|---|---|
| A | `Use-As-Dictionary` and `Content-Encoding: dcz` reach Chrome | the host strips them; on Cloudflare set Speed → Shared dictionaries to passthrough |
| B | `:placeholder` substitution in `_headers` values | no per-cell match patterns |
| C | `_headers` apply to the request path of a 200 rewrite; cells stay separate | you'd need one file per (cell, value) |
| D | `Vary: *` survives | never reuse a write URL within one tab |

`node tools/selftest.js` checks the self-test page against each `serve.js --fault`.

## Layout

| Path | What |
|---|---|
| `build.py` | site generator: dictionaries, probes, the writer page, the page, `_headers`, `_redirects` |
| `site/` | the deployable site (prebuilt) |
| `serve.js` | local static server applying `_headers` and 200 `_redirects`; `--fault`, `--goaway` simulate host behaviour |
| `selftest/` | the host self-test page (`selftest/build.py` builds `selftest/site/`) |
| `tools/` | headless-Chromium harnesses: `e2e.js` (the canvas, mouse), `touch.js` (finger strokes), `drops.js` (lost and hung writes), `zoom.js` (a browser zoomed out), `selftest.js`, `goaway.js` (ended connections); timings: `loadtime.js`, `drawtime.js`, `steptime.js` |
| `docs/` | ARCHITECTURE, HISTORY (what failed), BENCHMARKS |

## Status

- `make test` passes in headless Chromium 153: `tools/e2e.js` (clicks, drags, strokes that jump 6 cells a frame drawn
  as whole lines, one cell changed until its second writer has it, palette change, reload, repaints, browser restart),
  `tools/touch.js` (finger strokes on a phone viewport: slow, quick, back and forth, fast diagonal, tap),
  `tools/drops.js` (writes whose request is lost, or whose writer document fails or never comes) and
  `tools/zoom.js` (all 16 colours at 25% zoom, and the zoom changed before and after they are saved).
- No undo (docs/HISTORY.md §8). A cell can change about 110 times
  per page load before its writes stop (its spinner then stays); a reload resets that.
- A touch stroke trails the finger by the touch slop, about a cell on a phone, and a touch drag runs at ~8–12 fps
  in desktop Chromium (docs/ARCHITECTURE.md, Touch).
- The console shows `ERR_UNEXPECTED_CONTENT_DICTIONARY_HEADER` 15 times per painted cell: the probes answering "no"
  (fewer for the first colours: a cell asks for four at a time until one answers). Cloudflare ends connections after
  ~10,000 requests and Chrome drops some queued probes; the page notices and reads the blank cells again
  (docs/ARCHITECTURE.md, "Retry").
- A load reads 480 cells with up to 7,680 probes, a fully painted canvas with about 4,800 (docs/BENCHMARKS.md, "The
  canvas").
- Capacity: 500 dictionaries per top-level site, log₂K bits each; this canvas uses 480 × 4 bits.
