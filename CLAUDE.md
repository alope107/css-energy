# css-energy

Four projects: `css-physics/`, `js-minus-js/`, `paint/` and `css-fps/` ({ Cascade }, a first-person game on a fork of
css-physics's engine), each with its own CLAUDE.md. `COMPARISON.md` compares their techniques.

**Seeing what the user sees:** css-fps has a frame recorder (`css-fps/tools/rec/`, `make rec` in `css-fps/`: http://localhost:8767/).
The user plays in it in their own Chrome and presses S after a glitch; the last seconds land in `css-fps/captures/<time>/`
(of the checkout or worktree whose server they used) as every frame drawn, contact sheets, the engine state per frame and
their marked frames with notes (`notes.json`: read it first). `css-fps/CLAUDE.md` has the details and the tools that
redraw a captured frame. Offer it when a visual bug is hard to describe.

## Shared code

- `shared/` is harness code the projects' tools use (browser profiles, tracing, A/B timing, motion checks, freezing,
  ablation, make checks) and `shared/py/cssgraph`, the library the generators write CSS with (`shared/README.md`). A
  change there touches every project: run `make check` at the repo root (`RERUN=1 make check` before a merge):
  `make test-shared`, css-physics `bash tools/smoke.sh 16`, `statcheck`, `make test`, `make invariants`, js-minus-js `make test`, `make l3`,
  `make l5-smoke`, css-fps `make smoke`, `make show-check`, `make touch-check`, `make sim-check` and `make invariants`, paint `make test`, the root's `make engine-check`,
  each skipped while nothing it depends on changed, then one PASS/FAIL line each. The ones without a browser run at once
  (`make check-quick`: only those), then the physics ones, on frames they issue themselves, at once too; js-minus-js's and
  paint's browser ones after them, in turn. None depends on the machine's load.
- css-physics's solver, `css-physics/src/rigid3d.py` (+ `rigid3d.css`), is css-fps's too: after changing it run
  css-physics `bash tools/smoke.sh 16` and css-fps `make smoke` and `make show-check` (the presentation page moves the
  solver's walls); `css-physics/tools/same-output.sh` checks a refactor leaves both generators' output byte-identical.
- Generated CSS is labelled: a header, then `/* === Section === */` and `/* --- Group --- */` comments, written
  through `shared/py/csslabel.py` by every generator, which fails the build if a rule comes before the first section.
  Label new CSS as you add it; the conventions are in `shared/README.md#labels-in-generated-css`.
  `python3 shared/py/csslabel.py <page>` prints a built page's outline.
- css-physics and js-minus-js launch Chromium with different flags (`shared/js/browser.js` profiles). Their
  benchmark numbers were taken with those flags; don't unify them without re-measuring both. paint's and css-fps's tools
  use the `physics` profile.
- `engine/` checks the Chrome behaviour css-physics and js-minus-js depend on: `make engine-check` (facts,
  pass/fail, ~20 s) and `make engine-costs` (the style-engine cost table against the docs, ~2 min, no other browser
  jobs). Run both after a Chrome upgrade; `engine/README.md` lists the facts, which notes cite them, and what isn't
  checked.

## Flaky tests aren't accepted

A failing test is never answered by running it again until it passes. A test that fails sometimes is failing: find the
cause, then either
- **fix the real bug** it points to, or
- **fix the test**, if the test is what's wrong (a wall-clock wait, a race in the harness, a limit that depends on load).

A pass on a second run settles nothing, and neither does "it's flaky", "the machine was busy" or "it fails on `main`
too". Repeat a test only to reproduce the failure or to show that the fix holds, and report the failures you saw, not
just the last pass. Don't merge, or call the work done, with one unexplained. How to write a real-time check that load
can't fail: `shared/README.md#parallel-runs`.

## Checks in make

- The slow checks are make targets that make skips while nothing they depend on changed since they last passed
  (css-physics `smoke.sh`, js-minus-js `make l2`, `fuzz`, `fuzz-quick`, `l3`, `l5`, `l5-smoke`, `l5-input`, paint
  `make test`, `make engine-check`). A check depends on the shared files its harness loads, not on all of `shared/`.
  A skipped check prints `up to date: … passed <time>` and the end of that pass's log.
- **The evidence before a merge is a real run: `RERUN=1`** (`RERUN=1 make l3`, `RERUN=1 bash tools/smoke.sh 16`).
  It is for evidence, not for getting past a failure. When you paste an `up to date` result while iterating, say it
  wasn't re-run.
- `shared/README.md#checks-in-make` says what each check depends on and what make can't see.
- Every check prints the same verdict: `PASS name: …` / `FAIL name: …` per case, then `PASS n/n` or `FAIL k of n: …`,
  and its exit status says the same (`shared/README.md#passfail`). Paste those lines as evidence.
- js-minus-js's checks and paint's self-test run in parallel (`JOBS`, `SHARDS`), with the serial run's verdicts.
- **css-physics's and css-fps's checks run on frames they issue themselves** (Chrome; `shared/js/pump.js`): page time is a
  number of frames, not the clock. Run them beside anything, at any load: a failure is the page's, and it's there every
  time. In Firefox, WebKit or Safari, and with `PUMP=0`, they're in real time: start those alone, with no other browser job
  or fuzz beside them (`shared/README.md#checks-on-issued-frames`).
- **Machine too noisy? Use the cloud, don't wait for quiet.** `offload.py --cloud CHECK…` or `offload.py --run 'any command'`
  runs it on a VM with nothing beside it: real-time checks, paint, and A/B timings (their ratios). Uncommitted work and an
  unpushed `main` are fine: it makes a commit of your own changes to push to `ci/<branch>`
  (`shared/README.md#offloading-checks`).

## Performance testing

- **Don't use the bench-lease queue** (`shared/py/bench.py`, only on branch `bench-queue`): its waits slowed everyone
  down. It is switched off machine-wide (`/tmp/css-energy-bench/off`).
- Interleave instead: A against B in one process, alternating rounds (`shared/js/ab.js`), more rounds when it's noisy.
  If the A/A ratio still won't settle, send the same `ab.js` command to the cloud (`offload.py --run`, above): the same page
  against itself had an IQR of 0.96–1.01 there and 0.85–1.27 here. Ratios only; ms for the docs are this machine's.
  Other sessions' work runs alongside; say in the report that the timings were interleaved, unleased.
- Exception: an agent the user explicitly gives priority. While it measures, the others hold off their timing runs,
  and only it may take a real lease (`BENCH_LEASE=force`, with `bench-queue`'s `bench.py`).

## Browser bugs

The projects lean on corners of the engines, so they run into browser bugs. Don't go looking for them, but when one
turns up (a wrong result, an invalidation that doesn't happen, a crash, a spec violation, in any browser):
- Research it: the spec text, the browser's tracker (bugzilla.mozilla.org's REST API, issues.chromium.org,
  bugs.webkit.org), WPT coverage, and the engine source if that helps.
- If it's already reported, note the report in `bugs/README.md`. If not, write a minimal reproduction in `bugs/`: one
  self-contained HTML file, pass/fail visible without script, the observed results and spec text in a closing comment
  (`bugs/README.md` has the conventions), and list it there.
- Don't file reports: the user reviews the MREs and files them.

## Deploys

- `.github/workflows/deploy.yml` deploys to Cloudflare Workers (`*.auberon.workers.dev`): `main` → production,
  a branch named `preview…` → a preview of the projects it changed, other branches → nothing. `deploy/README.md`
  has the setup and the trust model.
- **Push only when the user asks.** One standing exception (user, 2026-12-22): your own work to a `ci/<branch>` branch,
  for `offload.py`'s cloud runs. It's public and deploys nothing. To preview a branch, push it under a `preview` name
  (`git push origin <branch>:preview-<branch>`), which publishes a public preview. Then `deploy/status.sh` waits for
  the run and prints the preview URLs; give the user the `<version>` URL along with the local link.
- `deploy/assemble.sh <project> <dir>` builds exactly what CI deploys.
- Stop every server you start except the ones you hand to the user. Stray ports make VS Code stop auto-forwarding.

## User rules (all projects)

- Be terse and direct.
- Explain your reasoning, not just the answer.
- **Install any tool your task needs** (numpy, pillow, ffmpeg, an apt package, …) without asking. Prefer a venv or your
  scratchpad to a system-wide install, and say in your report what you installed and where. This is for your own tooling:
  a new dependency of a project's build or checks is a design change, so raise it first (css-physics's Python is stdlib only).
- **Never touch anything under `.auberon/`.** It holds the user's own worktrees. Don't create, edit, delete or build
  files there. Read them only when the user points you at them. Put examples and builds in your own branch or worktree instead.
- **Never merge into `main` until the user says so.** That covers merges of any kind, rebasing or cherry-picking
  onto it, and committing on it directly. Finish the work on a branch or worktree, report, and wait. A go-ahead
  for one merge doesn't cover the next.
- **Whenever you have something new for the user, build it and give them a link to test it by hand, plus the
  build's path.**
  - Serve the repo root in the background:
    `python3 -m http.server 8765 --bind 127.0.0.1 --protocol HTTP/1.1 --directory /workspaces/css-energy` (VS Code
    forwards the port; over HTTP/1.0 the forwarding drops some of a page's files: `shared/README.md#safari-on-the-mac-host`).
  - Link `http://localhost:8765/<path from the repo root>`. A worktree's build is under
    `.claude/worktrees/<name>/`.
  - Check the link with `curl -sI` before handing it over.
  - This is on top of the project's own tests, not instead of them: run those first, as each CLAUDE.md says.

| Project | Build | Lands in |
|---|---|---|
| js-minus-js | `make page` (in `js-minus-js/`) | `js-minus-js/build/js_in_css.xhtml` (its stylesheets in `build/js_in_css/`) |
| css-physics | `python3 src/build3d.py out/<name>.html` (in `css-physics/`) | `css-physics/out/<name>.html` (the 16-body page; it links `<name>-N.html` for 8–32; stylesheets in `out/<name>/`) |
| css-fps | `make page` (in `css-fps/`) | `css-fps/out/cascade.html` (one file, CSS inline) |
| paint | `python3 build.py` (in `paint/`) | `paint/site/`. It needs response headers the repo-root `http.server` doesn't send: serve it with `node serve.js site 8766` (in `paint/`) and link `http://localhost:8766/` |
