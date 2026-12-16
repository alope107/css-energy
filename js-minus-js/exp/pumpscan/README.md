# pumpscan: taking the editor scan off the frame clock

**Status (2026-12-16): in the page** (branch `jmj-pump`, `readback/ui_rb.py`, ARCHITECTURE §4, BENCHMARKS §29–30).
"Left to do" 1–6 are done there (2 as START 2 + HOLD 1: a column a pass from a frame's third pass; 3 with H = half the
longest row, not 32; 5 without its `engine-check` probes). "~0 at Run" is done another way: the page reads while the
editor is blurred (no fingerprint), so a click on Run reads at its mousedown and Run finds the text read. FizzBuzz's
read on the Run path went from ~1.84 s (48 frames) to ~0.43 s (one frame) on an E-core, and to none when the editor was
blurred before the click.

Question: can the time to read the editor (ARCHITECTURE §4, one column a frame) be removed almost entirely, not trimmed?

Measured 2026-12-14 on headless Chrome for Testing **158** (not the repo's 153), a 2-core cloud VM, `tools/browser.js`'s
`fontcpu` flags. Timings on this machine are noisy (identical runs differ up to 2–3×), so each number below is a range
or a median of interleaved runs. Correctness results were the same in every run.

## Verdict

- **The scan is slow because of its clock, not its reading.** Reshaping the rows at a column and reading their
  sentinels costs 0.8–2.0 ms a column with 8 rows and 1.8–3.7 ms with 24 (`serial.js`). Today's scan pays ~23 ms a
  column (BENCHMARKS §21). The rest goes to the frame and to the latch and probe machinery, and a frame-locked scan can't
  go below one vsync per column anyway: 47 columns × 16.7 ms ≈ 0.8 s however lean the frame gets.
- **The pass pump clocks the scan exactly, many columns a frame.** With `SCAN` driven by a pass counter and D nested
  remembered-size elements (survey PRIMITIVES.md finding 1), every row reads the counter's column in every pass
  (40/40 samples at D = 0, 16, 32, 48) at D + 2 passes a frame.
- **Per-pass latches work**: remembered-size cells, one per (row, column), visible only while their column is read
  (finding 2). After one sweep alone, 0 of 512 cells were wrong, provided each column is held for 2 passes. The first
  ~2–3 passes of a frame don't record remembered sizes, so with 1 pass a column the columns read at frame starts are
  lost (23–33/512 wrong, e.g. columns 8–9, 27–28, 46).
- **Isolated, a pumped sweep of FizzBuzz's 8 rows × 64 columns took a median of 444 ms, against 3,682 ms for today's
  scan** (5 rounds interleaved, fresh browser per run, both timed by style polling, which slows both). That's ~8×. It is
  not yet the page: see "Left to do".
- **Fully parallel reading would be ~50–90 ms for all 1,536 cells in one layout** (`parallel.js`, every column right),
  but it needs the text in many shaping runs at once, and nothing found duplicates typed text without script (below).
- **~0 at Run comes from moving the sweep into editing time**, not from a faster sweep alone (untested design below).

## Where the time goes

| | ms | |
|---|---|---|
| Today's scan, FizzBuzz, Run → `--rbready` | 1,866–3,876 | 8 runs, two sessions |
| Reshape + read one column, no latches (`serial.js`) | 0.8–2.0 (8 rows), 1.8–3.7 (24 rows) | 64 steps of forced layout |
| Every column of every row in one layout (`parallel.js`, a row's text per element) | 47–65 (512 elements), 56–87 (1,536) | all read right |
| The same with the whole program in every element (what one `attr()` string gives) | 135–153 (512), 455–460 (1,536) | shaping grows with the text per element |

## Duplicating the text (the parallel route): not available

- **Form GET into a `data:` child, the text then in an attribute and `attr()` copied into every reader** (`forms.js`).
  Blink ignores `enctype="text/plain"` on GET (as the spec says), so the query is always urlencoded: a space becomes `+`
  and a typed `+` is `%2B`, which the `data:` URL decodes to `+`. Spaces and pluses arrive identical, and `i++` can't be
  told from `i  `. Even fixed, each Run would reload the whole machine in an opaque-origin child, and a whole-program
  string per element costs ~0.45 s a layout.
- **`<selectedcontent>`** re-clones the selected `<option>` on every mutation (a live DOM copy), but keys typed into an
  editor inside the option go to the select's typeahead (`selectedcontent.js`): nothing can be typed there.
- **SVG `<use>`** clones SVG text but drops a `foreignObject` (`use.js`, `out/use.png`).

## The pumped scan (`mkscan.py`, `scan.js`)

`mkscan.py D HOLD LATCH START out/x.html`. D: pump depth. HOLD: passes a column. LATCH 1: the latch cells. START 0
sweeps forever; START > 0 sweeps once from that pass.

| Page | passes / frame | ms / pass | check |
|---|---|---|---|
| clock only, D 0 | 2 | 8.3 | 40/40 |
| clock only, D 16 | 17.5–18.8 | 1.1–3.4 | 40/40 |
| clock only, D 32 | 31–34 | 1.2–6.2 | 40/40 |
| clock only, D 48 | 43–50 | 1.1–6.8 | 40/40 |
| latches, D 16, sweeping | 18.2–19.1 | 3.6–5.0 | cells 0/512 wrong |
| latches, D 32, sweeping | 32.6–32.8 | 4.5–4.6 | cells 0/512 wrong |
| one sweep, D 16, HOLD 1 | | | 23–33/512 wrong (frame starts) |
| one sweep, D 16, HOLD 2 / 3 | | 328–723 ms a sweep | 0/512 |
| one sweep, D 32, HOLD 1 | | | 8–15/512 wrong |
| one sweep, D 32, HOLD 2 / 3 | | 832–1,611 ms a sweep | 0/512 |

How the latches ended up (each step was a failure first):
- `anchor-size()` from a cell to a row's sentinel needs the sentinel to be an acceptable anchor: no positioned
  wrapper around the cells (it became their containing block), and no `content-visibility: auto` element around both
  (its containment hides the anchor). Both read 0 silently.
- Cells must be deeper than the nest to record every pass (finding 2), but inside the nest's innermost element every
  pass re-laid out all 512 of them (5.5–16.5 ms a pass). Outside the nest under D + 2 `display: contents` wrappers they
  still record every pass, at 3.6–5 ms.
- With `--n` and `--col` inherited, every pass restyled every cell. They don't inherit now: each reader takes them
  with explicit `inherit`, and a column group's hit flag is the only inherited value its cells see.
- Cells fed by view-timeline registers instead of anchors latched one value for a whole row: not pursued.

## Left to do before it's the page's scan

1. **Per-pass cost on the real page.** Every pumped pass is a whole-document style and layout. The page's other
   per-pass work (the CPU's ~358 registers at ~20 µs each when active, BENCHMARKS §15; anything animated) is paid on
   every pass of the sweep. Measure with the pump inside `ui_rb.py` before believing the 8×.
2. **Advance only on recording passes**, instead of HOLD 2. Clock the column with the same primitive as the latch (a
   remembered-size counter only moves when remembered sizes record), or advance when the column's cells read back
   equal to the sentinels. That's ~64 + 3/frame passes instead of 128.
3. **Two columns a pass**: the row's `::after` can read column j + 32 in the same pass as `::before` reads j (another
   CAP lookup under the same condition set, no wide glyph, so ENGINE_NOTES 84 doesn't apply).
4. **Cheaper cells.** 1,536 anchored abspos cells re-laid out each pass are most of the 3.6 ms against the ~1 ms
   clock. A cell needs layout only in the pass it's hit.
5. **The pump off when not scanning** (its nest stops changing), and `engine-check` probes for finding 1 and the
   frame-start gap: both are Blink scheduling details.
6. Feed the compile chain from the new cells (today it reads `--ch<k>_<j>` registers over the transition latches).

## ~0 at Run: sweep while editing (not built: the page reads while blurred instead, ARCHITECTURE §4)

With a sweep of a few hundred ms, the sweep can run after each edit instead of after Run, and Run then finds the text
already read. Today scanning while editing was dropped for two reasons (BENCHMARKS §7a, ENGINE_NOTES 47): the frame
cost while idle, and a selection painted at GPOS-shifted positions.
- Idle cost: sweep only when a row changed. A second, always-on sentinel per row carrying a fingerprint of the row
  (a polynomial hash mod p, carried rightward through the carrier glyphs as RPROP carries a code) shows a change in one
  layout. A single-character change always changes it; a multi-character change of equal length collides with
  probability ~1/p, ~1/p² with two hashes.
- Selection: the GPOS is the leading sentinel's cancelling kern. A trailing sentinel (RPROP, which the font already
  has) leaves the visible glyphs unshifted. Empty lines' placeholder `<br>` is why the sentinels lead today
  (ENGINE_NOTES 78): those rows would get no trailing sentinel and read as empty, which they are.
- Run: rows whose fingerprint matches the one latched at their last sweep are already read; only a row edited in the
  last few hundred ms needs its sweep finished.

## Commands

```
./font.sh                                    # out/probe64.woff2 (readback/mkfont2.py)
node serial.js; node parallel.js             # the floor and the ceiling
node forms.js; node selectedcontent.js; node use.js
python3 mkscan.py 16 1 0 0 out/clock_d16.html && node scan.js out/clock_d16.html                  # the clock
python3 mkscan.py 16 2 1 1000 out/latch_once_d16_h2.html && node scan.js out/latch_once_d16_h2.html  # one sweep, latched
python3 mkscan.py 16 2 1 1000 out/latch_once_d16_h2.html && python3 mkscan.py 32 2 1 1000 out/latch_once_d32_h2.html && node ab.js 5   # against today's page (dist/)
```
`NESTCV=visible` builds the nest uncontained (slower; it was needed only while the cells sat inside it).
