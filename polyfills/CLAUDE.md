# polyfills

Pure-CSS polyfills, one stylesheet per feature (`src/`). Read README.md first: the index says what each file does.

## Hard rules
- No JavaScript in `src/`. JS is fine in `test/` (harness only).
- Drop-in first: a file works when linked, with the feature used through custom properties (or a class when a
  selector can't be avoided). Internal names start with `--_`; nothing outside `:where()` adds specificity.
- A native path goes in `@supports (…) { … }` between `/* native */` and `/* /native */`; the fallback's guard is
  written `@supports not (…) /* fallback */ {`. The harness relies on both markers to test the fallback where the
  feature exists.
- Linking a file must change nothing where its feature isn't used. A rule that sets a real property on every
  element goes through a helper and `var(--_helper, revert-layer)` in `@layer polyfill.<name>` (README.md,
  "Inert universal rules"); `make test T=inert` checks all files together.
- Every file opens with a comment: what it polyfills (spec and status), how to use it, how it works, its limits, and
  prior art with links. Keep it current when the code changes.
- Generated files and blocks (`gen/*.py`) are edited through their generator, then regenerated.
- Test every change in all three engines (`make test T=<case>`) and report the summary lines. A check that can't
  pass in an engine is a `t.skip` with the reason, never a loosened tolerance that hides it.

## Commands (in polyfills/)
- `make setup`: npm packages (pngjs, culori and colorjs.io as test references). Browsers: Playwright's Chromium,
  Firefox and WebKit, at `PLAYWRIGHT_BROWSERS_PATH`.
- `make test` (~3 min): every case, every engine. `make test T=random,color`: named cases. `ENGINES=webkit`,
  `NATIVE=1` (keep native blocks), `DUMP=dir` (save `t.shot` screenshots).
- `make gen`: rerun the generators (tree, color, corner, toggles).

## Layout
- `src/*.css`: the polyfills. `gen/*.py`: generators for sibling-index/child-count, color-contrast, corner-shape,
  toggles.
- `test/run.js`: the harness (serves this folder as http://pf.test/, strips native blocks, runs each case in each
  engine). `test/pages/<case>.html` + `test/cases/<case>.js` (`check(t)`: `t.ok`, `t.skip`, `t.eval`, `t.has`,
  `t.shot`, `t.diff`).
- `demo/index.html`: the gallery, one live example per polyfill (`make demo` writes `out/gallery.html`, all CSS inlined).
