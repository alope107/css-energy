# Benchmarks

Measured in headless Chromium 153.0.8010.12 (Playwright's build) and, where marked, 141.0.7390.37, in a cloud sandbox:
a slower machine than the Ubuntu mini PC the other projects' numbers come from, and without a GPU. Servers were local:
Python's `http.server` (HTTP/1.1, one connection per request), a Node HTTP/2 server, and `serve.js`. Compare numbers
within this file, not with the other projects'. The measurements of 2026-12-23 are from the mini PC, with many other
programs running (load 60–100 on 16 threads): the ratios hold, the times are several times those of a quiet machine.

## Capacity

| What | Value | Source |
|---|---|---|
| Dictionaries per profile | 1,000 | `kDictionaryMaxCountPerNetworkContext` |
| Dictionaries per top-level site | 500 | `cache_max_count_per_site() = cache_max_count_ / 2`; 512 written, 12 lost (141) |
| Two sites | 480 + 480, 0 lost | measured (153) |
| Frames under one site | share its 500 | 4 frames of other origins × 480 random bits: about 110–170 survive each (estimated from mismatch counts) |
| Frames per page | ~1,000 | 17 `<iframe>`s per cell: loads stopped at cell 59 (1,000 frames) |

## Correctness (all 0 errors)

| Test | Result |
|---|---|
| K = 2, 500 cells, 5 random rewrite rounds + browser restart | 0 errors |
| K = 16, 480 cells, 2 rounds + restart | 0 errors |
| K = 256, 480 cells written, 40 read per round, HTTP/1.1 and HTTP/2, + restart | 0 errors |
| K = 4096, 480 cells written, 6 read, HTTP/2, + restart | 0 errors |
| Canvas, end to end (`tools/e2e.js`, seeds 3 and 11, HTTP/1.1 and HTTP/2) | 0 mismatches |

## Read throughput

Probes cost the same as plain images; the limit is requests per second.

| Server | Plain images | dcz probes |
|---|---|---|
| Python `http.server`, HTTP/1.1 | 108 /s | 111 /s |
| Node HTTP/2 | 345 /s | 299 /s |

| Read | Requests | Time | Server |
|---|---|---|---|
| K = 16, 480 cells | 7,680 | 48–51 s | Python HTTP/1.1 |
| K = 256, 40 cells | 10,240 | 66–67 s | Python HTTP/1.1 |
| K = 256, 40 cells | 10,240 | 34–41 s | Node HTTP/2 |
| K = 4096, 6 cells | 24,576 | 208 s (24k images on one page) | Node HTTP/2 |

## The canvas

| Measure | Value |
|---|---|
| First load, 7,680 probes | 25–47 s (HTTP/2 or HTTP/1.1, `serve.js`; measured when each cell was a document) |
| Writes, 480 cells at once | 2.5–5.6 s |
| `<link rel=compression-dictionary>` delay after its page loads | ~120–180 ms; ~24–30 s while the page is still probing (it waits for main-thread idle) |
| Live (Cloudflare Workers): cells the first pass loses per reload | 0–31, most loads; HTTP/2 `GOAWAY` or HTTP/3 close after ~10,000 requests per connection (HISTORY §6) |
| Workers preview: first pass lost / after the retry | 0–32 / 0 per load, 5 loads |
| Local HTTP/2, `--goaway 10000`: first pass lost / after the retry | 0–32 / 0 per load, 11 loads (before the waves) |
| The same with waves and canaries, `--goaway 2500` (2026-12-23): first pass lost / after the second look | 5–92 / 0, 8 loads; the second look asked for 16 probes per lost cell and no more |
| Console errors per load | 3–15 `ERR_UNEXPECTED_CONTENT_DICTIONARY_HEADER` per painted cell, 9 on average over the colours; 0 from cells never written |
| Files deployed | 37 (`site/`), 4 `_redirects` rules, 5 `_headers` rules |

### Loading a saved picture (2026-12-23)

`tools/loadtime.js --h2`, 480 cells painted at random, `main` at 3a44827 (all 16 probes of every cell at once) against
waves, interleaved: medians, and the ratio within a round, median and interquartile range. 0 wrong cells in every load.
Load average 16–28 on 16 threads, 5 rounds, `main` measured twice for the noise. The last columns are an earlier run at
load 60–100, 3 rounds: the busier the machine, the more the smaller number of requests gains.

| | before → now | ratio | `main` against itself | at load 60–100 | ratio |
|---|---|---|---|---|---|
| all of the colours there, s | 10.3 → 7.6 | 0.80 (0.78–0.85) | 0.95 (0.90–0.97) | 47.6 → 28.0 | 0.62 (0.60–0.69) |
| half of them, s | 5.6 → 5.4 | 1.02 (0.83–1.21) | 0.97 (0.97–1.01) | 24.3 → 21.0 | 0.75 (0.70–0.91) |
| probes sent | 7,680 → 5,676 | 0.74 | 1.00 | 7,680 → 6,164 | 0.80 (0.77–0.81) |
| CPU of the renderer, s | 10.7 → 8.8 | 0.82 | 1.01 (0.95–1.03) | 19.1 → 14.0 | 0.70 (0.65–0.78) |
| CPU of the network service, s | 10.6 → 8.3 | 0.80 (0.80–0.81) | 1.00 (0.96–1.03) | 19.3 → 15.1 | 0.73 (0.73–0.77) |

**A picture comes in by colour now**, the low ones first, and the high ones later than before. Median arrival of the
cells of each group of four, same run:

| | before → now, s | ratio | `main` against itself | slow line: before → now, s | ratio |
|---|---|---|---|---|---|
| colours 0–3 | 5.3 → 2.2 | 0.53 (0.41–0.54) | 1.09 (1.04–1.27) | 12.4 → 4.3 | 0.35 (0.33–0.37) |
| colours 4–7 | 5.6 → 3.9 | 0.73 (0.57–0.99) | 0.96 (0.91–1.02) | 13.4 → 9.5 | 0.71 (0.69–0.74) |
| colours 8–11 | 5.7 → 6.1 | 1.18 (0.96–1.30) | 1.05 (1.03–1.13) | 13.6 → 14.5 | 1.07 (1.04–1.10) |
| colours 12–15 | 6.0 → 7.5 | 1.29 (1.25–1.40) | 0.82 (0.80–0.87) | 14.4 → 17.1 | 1.20 (1.14–1.26) |
| all | 10.3 → 7.6 | 0.80 (0.78–0.85) | 0.95 (0.90–0.97) | 25.1 → 17.8 | 0.71 (0.69–0.74) |

The slow line: every answer 200 ms later and 100 requests at a time, 2 rounds, no second `main` (a copy of `serve.js`:
its own allows 1,000 at a time, and with `--delay` over HTTP/2 it crashes when a browser drops a request).

- 4,800 probes would do (10 a cell on average): a sentinel comes a little before the last answers of its wave are laid
  out, and those cells ask for the next four as well.
- A blank canvas: 7,849 requests, against 15,360 when every blank cell was read twice.
- The cost: `index.html` is 1,299 KB, not 1,098 (33 KB in Brotli, not 29): the canaries, and a box per row for the
  strokes.

### What a step of painting costs (2026-12-23)

`tools/steptime.js`, 4 rounds, each step with real input: ms of the main thread's own CPU time, median, style / layout
/ all tasks, until two frames after the input. `before` is `main` at 3a44827, measured twice: the noise.

| Step | before | before, again | now | ratio |
|---|---|---|---|---|
| pick a colour | 242 / 128 / 464 | 272 / 142 / 481 | 52 / 15 / 129 | 0.27 |
| move to the next cell | 155 / 8 / 214 | 147 / 8 / 184 | 49 / 3 / 84 | 0.42 |
| press | 328 / 19 / 446 | 365 / 15 / 510 | 123 / 15 / 257 | 0.54 |
| drag, a cell | 282 / 15 / 388 | 312 / 17 / 436 | 90 / 11 / 211 | 0.51 |
| release | 215 / 4 / 264 | 253 / 3 / 326 | 122 / 0 / 206 | 0.70 |

That was at load 60–100. At load 34 the same steps took, before → now, all tasks: a pick 339 → 120 ms (0.35), the next
cell 140 → 97 (0.70), a press 305 → 211 (0.69), a dragged cell 268 → 156 (0.58), a release 230 → 168 (0.73).

Drawing fast with the mouse over the whole page (`tools/drawtime.js`, a 1.5 s zigzag, each cell in a new colour, a move
every 4 ms), before → now, at two loads of the machine. At load 16–24 (6 rounds, `main` twice) **the difference is within
the noise**; at 60–100 (2 rounds, no second `main`) it was large.

| | load 16–24 | ratio | `main` against itself | load 60–100 | ratio |
|---|---|---|---|---|---|
| main thread per frame, ms | 15 → 12 | 0.77 (0.75–0.89) | 0.79 (0.71–1.27) | 39 → 14 | 0.41 (0.34–0.48) |
| frames a second | 64 → 79 | 1.26 (1.10–1.32) | 1.27 (0.82–1.34) | 27 → 65 | 2.72 (2.26–3.18) |
| from the release until every cell is saved, s | 1.3 → 1.2 | 0.88 (0.56–0.99) | 0.72 (0.54–0.85) | 1.9 → 1.7 | 0.93 (0.75–1.11) |
| requests per cell painted again | 2.6 → 2.9 | 1.13 (1.06–1.20) | 0.93 (0.65–1.00) | 2.0 → 2.4 | 1.17 |
| first stroke, on a blank canvas: ms per frame | 42 → 27 | | 30 | 105 → 26 | |

- A cell painted again asks for a little more, since shorter frames let its clock take two slots in a change more often.
  A cell's first write is one document and one image, as before: the hang recovery costs a normal write nothing.
- Where the time went (`ARCHITECTURE.md#strokes`): the hover rules looked at the whole page, and a pick and each frame of
  a stroke restyled cells they didn't change.

## The tests

2026-12-23, the mini PC with many other programs running (load 50–85 on 16 threads), `main` at 3a44827 against today's,
each check in one browser (the self-test: `SHARDS=1`). CPU time is Node's and the browser's together, and depends on the
load far less than the wall time does.

| | before: wall, CPU | now: wall, CPU | why |
|---|---|---|---|
| `test-selftest` | 49 s, 8 s | 23 s, 9 s | a reload as soon as the lights can be right, not after 2 s |
| `test-e2e` | 756 s, 329 s | 340 s and 191 s, 131 and 117 s | HTTP/2, waves, cheaper picks and strokes, four loads for five |
| `test-touch` | 195 s, 131 s | 301 s, 81 s | HTTP/2, waves (this run at the highest load) |
| `test-drops` | 146 s, 139 s | 55 s, 27 s | four rows of cells, HTTP/2 (a hung request holds up no other), the clock 16 times as fast through the waits |

`make test` runs the last three side by side: 2 min 6 s for all four at load 34–61 (188 s of CPU), 1 min 27 s on a quiet
machine (136 s). `main`'s, one after another, add up to 19 min at load 50–85 (607 s of CPU).

## Against the other projects' RAM

| | In-page CSS RAM (js-minus-js `memtree.py` design) | Dictionary store |
|---|---|---|
| Read | ~0.2 ms per chained read, within one layout pass *(an earlier session's benchmark, not in js-minus-js's BENCHMARKS.md)* | K requests; at best one network round trip |
| Write | ~5 µs of style per written cell *(same)* | one request plus a disk commit; ~100–190 writes/s in a batch |
| Survives reload | no | yes |

The store is a disk, not RAM: read it once at boot, write back.
