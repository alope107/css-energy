---
name: rebuild-page
description: Rebuild dist/js_in_css.xhtml from source and verify it end to end in headless Chromium (after any compiler, runtime-library, machine or readback change).
---
# Rebuild and verify the page

1. **Build**: `make page` (~7 s, reproducible). It rebuilds `compiler/lib.json` if `lib_src.js` changed, then
   `build/ccimg.json` and `build/js_in_css.xhtml` (`machine/gen_css.py`: the CSS CPU, its ROM a table in the page).
   For a CPU change run `make test` (C1) and `make c2` first.
2. **Smoke-test**: `make l5-smoke` (~30 s). It must end `PASS n/n` (a program's line starts `PASS` or `FAIL`, then
   its JSON). `initial` is FizzBuzz, compared with Node's output. A `haltMs` near 240000 means the harness gave up
   waiting.
3. **Full test**, if the change could affect particular programs: `make l5 > build/l5.log 2>&1 &` (~5.5 min), then
   `tail -1 build/l5.log` (`PASS n/n`, or `FAIL k of n:` and the programs; `grep ^FAIL build/l5.log` for their lines).
4. **Ship**: `make dist`.
5. **Timing**, if wall time matters: compare FizzBuzz `haltMs` with `docs/BENCHMARKS.md`'s headline numbers, or better, A/B the old
   and new page (`.claude/skills/benchmark`).
