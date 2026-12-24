# shared/

Harness code the projects' tools import: launching Chromium, tracing, A/B timing, motion checks, freezing, ablation,
and checks as make targets; and `py/csslabel.py`, the one module every project's generator imports. The product pages
never run script. No npm dependencies here: `browser.js` loads `playwright` / `playwright-core` from the calling
project's `node_modules`.

| File | What | Used by |
|---|---|---|
| `js/browser.js` | `profile('physics' \| 'fontcpu' \| 'pump')`: `launch()`, `open()`, `fileUrl()`, `envArgs()` | every browser tool (css-physics via `tools/lib/physics.js`, js-minus-js via `tools/browser.js`, paint via `tools/lib.js`) |
| `webkits.py`, `js/webkit.js`, `js/webkitcheck.js` | WebKit builds for Linux that stand for the Safari versions people run (`WEBKIT=26.4`), and the frame WebKit really drew ([below](#webkit-by-safari-version)) | css-physics, css-fps `BROWSER=webkit`, `runid.js` |
| `js/safari.js` | the real Safari on the Mac host through `safaridriver`, behind the part of Playwright's API the evaluate-based tools use ([below](#safari-on-the-mac-host)) | css-physics `BROWSER=safari` (`tools/lib/physics.js`), `runid.js` |
| `js/safarirun.js` | a session with that Safari: every check that runs in it, and pictures, into one folder ([SAFARI.md](SAFARI.md)) | command line |
| `js/labserver.js`, `js/lab.js` (and the page: `labdevice.js`, `labpage.html`, `labqr.js`) | the device lab: any browser that opens one URL, a phone's too, runs the tools ([below](#device-lab)) | `BROWSER=lab`: css-physics (`tools/lib/physics.js`), css-fps (`tools/lib.js`), `runid.js`; `make lab` |
| `js/labhand.js` | a touch check done by someone's own fingers on a phone in the lab: says what to do, judges every frame | css-fps `experiments/touch/sticks-hand.js`, css-physics `experiments/touch/fingers-hand.js` |
| `js/page.js` | `countFrames`, `vars`, `pollUntil` | css-physics |
| `js/trace.js` | `record()`, `durations`, `median`, `bigmed`, `aggregate`, `selfTime`, `saveTrace`, presets `CATS` | css-physics `tr` and friends; js-minus-js `machine/trace.js` |
| `js/ab.js` | A/B timing (below) | both, command line |
| `js/filmstrip.js`, `js/transcheck.js` | motion checks: compositor contact sheet with a snap-back score; transition continuity | css-physics, js-minus-js `tools/filmstrip.js` |
| `js/freeze.js` | the wobbling-constant clock that freezes a page's state for profiling | css-physics `freeze3.js`, `freezegrab.js` |
| `py/ablate.py` | copies of a page with families of `@container` blocks removed (string/comment-aware, never overwrites the source) | css-physics `tools/ablate.py`; any js-minus-js page |
| `py/passprof.py` | passes per frame, style+layout ms and shaping ms from a saved trace | js-minus-js `machine/passprof.py`; css-physics `TRACE=… tools/tr.js` |
| `py/csslabel.py` | section and group comments in generated CSS, and the outline of a built page, its linked stylesheets included ([below](#labels-in-generated-css)) | every generator: css-physics `src/gen3d.py`, `src/build3d.py`; js-minus-js `machine/gen_css.py`, `machine/uipage.py`, `compiler/ccpage5.py`, `readback/ui_rb.py`, `net/nodecss/build.py`; paint `build.py`; css-fps `src/gen.py`, `src/build.py` |
| `py/fingers.py` | each finger on a touch screen as a pointer of its own, read by CSS without script: the markup and rules of the latches and sensors (its docstring has the mechanism) | css-fps `src/sticks.py`, css-physics `src/touch3d.py` |
| `py/cssdiff.py` | what changed between two builds' CSS, section by section, the same edit in many rules as one entry; builds git refs itself ([below](#cssdiff)) | command line, any project |
| `make/checks.mk`, `make/logged.sh`, `make/report.sh`, `js/runid.js`, `js/deps.js` | checks as make targets (below) | every project's Makefile |
| `make/checkall.py` | runs groups of checks, `--` between them, whatever each did (each group but the last at once, the last one after another), and ends with one verdict each | the repo root's `make check`, `check-quick`, `test-shared` |
| `js/verdict.js`, `py/verdict.py` | the one pass/fail format ([below](#passfail)) | every check |
| `android/` | Chromium for Android on the emulator under software emulation (no KVM): setup, start/stop, kernel-level touch, a CDP client, and `page.js`, which touches a page and compares every frame with what Chrome told it; touch semantics, not timing (`android/README.md`) | css-fps `experiments/touch/sticks-android.js`, `throttle-android.js`; css-physics `experiments/touch/fingers-android.js` |
| `js/touch.js` | `PHONE`, `PHONE_LANDSCAPE` (the phone a page opens as), `fingers(cdp)`: real touches through CDP (Chromium's touch and gesture handling), several at once | css-fps `tools/touch.js`, css-physics `touchcheck.js`, `hintcheck.js`, `tr.js`, paint `tools/touch.js`, `engine/check.js` |
| `js/pump.js` | pages whose clock is the frames the harness issues: the same registers at any load, many checks at once ([below](#checks-on-issued-frames)) | css-physics's and css-fps's browser checks |
| `js/serve.js` | `serve({dir} \| {handler})`: a local HTTP server on a free port (`url`, `close()`) | css-fps `tools/lib.js` `openParts` |
| `test/` | unit tests: `make test-shared` at the repo root; `test/lab_browsers.js`, the lab with real browsers as devices: `make lab-check` | |
| `exp/regs/` | register microbenchmarks (2026-12-07): one `REPORT.md` and its scripts per avenue | cited by css-physics's and js-minus-js's docs, `py/cssgraph` |

## Browser profiles

Every number in a project's `docs/BENCHMARKS.md` was taken with its own flags (`--disable-gpu` changes the raster and
compositor path). Don't merge the profiles without re-measuring both.

| Profile | Project | npm package | Executable | Flags |
|---|---|---|---|---|
| `physics` | css-physics, paint, css-fps | `playwright` | `CHROME`, else Playwright's Chromium, else the image's | `--no-sandbox` |
| `fontcpu` | js-minus-js | `playwright-core` | `CHROME`, else `@sparticuz/chromium` (Linux x64), else Playwright's, else the image's | `--no-sandbox --no-proxy-server --disable-gpu` |

`launch({args})` replaces the profile's flags; `launch({extraArgs: envArgs('FLAGS')})` appends. In the devcontainer
Playwright's own build is usually missing (the npm package is newer than the image), so `launch()` falls back to
`/usr/local/bin/chromium` and says so on stderr.

**A page at 2x** takes `--force-device-scale-factor=2` as well as Playwright's `deviceScaleFactor: 2`: that one changes only
what the page is told (`devicePixelRatio`), and Chrome goes on drawing at 1x (seen in a trace: the root pass of a 960x540
page is 960x540 without the flag, 1920x1080 with it). css-fps's `open()` adds the flag by itself.

## WebKit, by Safari version

```sh
python3 shared/webkits.py                    # the versions: 26.0, 26.2, 26.4, 27.0, 27.3, trunk; what is installed
python3 shared/webkits.py get 26.4           # fetch one into ~/webkits/ (100 MB, no root, never `playwright install`)
BROWSER=webkit WEBKIT=26.4 bash tools/smoke.sh 16      # then any tool that takes BROWSER=webkit (26.5 and 26.6 are 26.4's build)
await require('../../shared/js/webkit.js').picture(page, {path: 'x.png'})     # what WebKit's compositor drew, 3D and all
python3 shared/webkits.py check              # does each still behave as its Safari? (features, known bugs, the picture)
```

Each is the build Playwright made nearest the commit where Apple branched that Safari off WebKit's trunk, driven by the Playwright
of its own week. The features agree with MDN's data for every version, and the bugs seen in the real Safari 26.6.2 are there in
26.4's build, frame by frame (`css-physics/experiments/safari/inherit.js`). What it isn't: Apple's fixes picked onto the branch
later, Core Animation (scroll-driven animations of transforms run on another thread there since 26.4), a Mac's fonts, mouse and
speed. A pass here says that the page's CSS works in that engine; the last word is the Mac's ([SAFARI.md](SAFARI.md)).

- **When a new Safari comes out:** its branch point is the newest `main` commit in WebKit's tag for it; pick the build whose base is
  nearest (`webkits.py base` says what a build was made from), and add a row to `VERSIONS`. `check` has to pass.
- **Pictures:** `page.screenshot()` in WebKit paints the page again in software and flattens every 3D scene. `picture()` takes the
  frame from the inspector's screencast, which is what the compositor made. Against Chromium's picture of the same static 3D
  scene 0.2–0.3% of the pixels differ (edges), `page.screenshot()` 3.8%.
- **Playwright's own WebKit** (no `WEBKIT`) is the trunk of a few weeks ago: newer than any Safari, so it says what will work.
- **Not on the cloud yet** ([offloading](#offloading-checks)): the VM's network settings refuse `cdn.playwright.dev`, where every
  WebKit comes from (HTTP 403, 2026-12-23). One setting, the user's: allow that host in the cloud environment (npm's registry is
  allowed already). Until then WebKit checks run here only.

## Safari on the Mac host

A whole session in one command, and what to do on the Mac: [SAFARI.md](SAFARI.md). This section is how the driver works.

The devcontainer runs on a Mac (Docker Desktop), so the tools can drive the Mac's own Safari through `safaridriver`
(WebDriver): css-physics's evaluate-based tools take `BROWSER=safari`, `smoke.sh` included. Setup on the Mac, once:
Safari's Settings > Advanced > "Show features for web developers", then Develop > Allow Remote Automation, and
`safaridriver --enable`. Then leave `caffeinate -d safaridriver -p 4444` running (`caffeinate -d`: the display stays awake).

- **Reaching it.** `host.docker.internal` resolves to the Mac (use its IPv4 address: the IPv6 one is unreachable);
  safaridriver binds to the Mac's localhost, which Docker Desktop passes through, and refuses any request whose `Host`
  header isn't localhost, so `safari.js` sends `Host: localhost:4444`. `SAFARIDRIVER=http://host:port` overrides.
- **Pages.** Safari loads them from the repo-root server (`python3 -m http.server 8765 --bind 127.0.0.1 --protocol
  HTTP/1.1 --directory /workspaces/css-energy`, the main checkout, worktrees included) through VS Code's forwarding of port 8765; a path or
  `file://` URL under the main checkout becomes `http://localhost:8765/<path>`. If Safari shows "can't connect",
  VS Code isn't forwarding 8765: check its Ports panel.
- **One session at a time**, in a visible Safari window that automation takes over (touching it ends the session).
  safaridriver can't list sessions, so `safari.js` keeps the open one's id in `$TMPDIR/css-energy-safari.session` and
  closes it however the tool exits. Commands run in order per session: a tool killed inside `evaluate` leaves Safari
  paired until its script times out (`SAFARI_SCRIPT_MS`, 120 s); the next tool waits for that. "Already paired with
  another WebDriver session" with no session file: restart safaridriver.
- **Mouse drags** sampled between moves send one actions command per move, and safaridriver forgets the pressed button
  after the first ([`../bugs/safaridriver-pressed-button.sh`](../bugs/safaridriver-pressed-button.sh)): Safari ends
  `:active` mid-drag. While the button is down `safari.js` starts every move with a `pointerDown` again, which keeps
  `:active` on (the page sees another mousedown per move; no script here listens).
- **Serve with HTTP/1.1.** `python3 -m http.server` speaks HTTP/1.0 unless told otherwise: a connection per file,
  and VS Code's port forwarding drops or stalls some of a page's 15 parallel ones. Uncached (`no-store`), 15 of 20
  loads of the 32-body page lost a stylesheet (the engine never runs, and the load event comes anyway) and the
  single-file pages stalled mid-parse; gzip alone made it 8 of 20; `--protocol HTTP/1.1` (keep-alive), 0 of 20, and 0
  of 10 single-file loads (2026-10-25). With HTTP/1.0 a by-hand test in Safari can look dead until reloaded. `goto`
  still loads the page again after 10 s without progress, or when a linked stylesheet is missing (4 tries, said on
  stderr).
- **A hidden window draws no frames.** The automation window can come up minimized or behind (the page `hidden`,
  a frame every few seconds); `goto` maximizes it then, and says so on stderr if it stays hidden (the Mac's display
  asleep or locked: nothing to do from here).
- **What you get:** `evaluate` (promises awaited), computed styles, element boxes, mouse input, window screenshots at
  the Mac's device pixel ratio. **What you don't:** CDP (no tracing, virtual time, screencast or touch), console
  logs, parallel runs. Motion is sampled from inside the page (`requestAnimationFrame`).
- `runid.js safari` opens a session to read the version, so a check's pass is tied to the Safari version it ran on.

## Device lab

`make lab` at the repo root serves one page and prints its URL. Every browser that has it open is a device the tools can
use: the Mac's Chrome (a real GPU) or Safari, a phone, two of them at once. Only `fetch` is used, no WebDriver and no CDP, so any
browser works, and a connection that drops comes back.

```bash
make lab                                                          # leave it running, open the URL on the Mac
cd css-physics && BROWSER=lab bash tools/smoke.sh 16              # on every device, in turn: PASS/FAIL per device
BROWSER=lab LAB_DEVICE=iphone node tools/perf3.js out/p16.html    # on one: its number, or part of its name
node shared/js/lab.js fps css-fps/out/cascade.html                # frame times; also: devices, eval, speed (the SLOW= that matches a phone)
node shared/js/lab.js ask css-fps/out/cascade.html 'Walk, then look around while walking' 6    # a person does it
(cd css-fps && node experiments/touch/sticks-hand.js)             # … and is judged: every frame, each stick under its thumb
```

**A phone.** VS Code forwards port 8771 to the Mac's `localhost` only. Any of these gets a phone to it:
- **Android on the Mac's USB**: `adb reverse tcp:8771 tcp:8771` on the Mac, then open the printed `localhost` URL on the phone. The
  best one: nothing is opened to the network, and the screen stays on (that needs `https` or `localhost`).
- **The same Wi-Fi**: in VS Code's *user* settings on the Mac, `"remote.localPortHost": "allInterfaces"`; stop and
  re-forward 8771 in the Ports panel. `make lab AT=<the Mac's name>.local` prints the phone's URL and a QR code. Every
  forwarded port is open to that network until the setting is `localhost` again. Set the phone's auto-lock to never.
- **The GPU container** (`.devcontainer/README.md`) publishes 8771 on the mini PC: `HOST=0.0.0.0 make lab AT=<its address>`.

**What a tool gets:** `evaluate`, element boxes, `setViewportSize`: the page runs in a frame of the size asked for, scaled
down to fit; `LAB_VIEW=device` gives it the device's own size. **What it doesn't:** real input, pictures, CDP; those calls
stop with a message (`page.trusted` is false). `page.ask(say, {seconds, read})` shows the person an instruction and returns every
touch (`log`, as `android/page.js`'s) and every frame (`s`, with what `read` returns). Without a device named, a tool runs once per device;
`LAB_AT_ONCE=1` runs them side by side (not xcheck or grabtest: their temporary pages share a name).

**Safety.** It runs code in the pages it serves: 127.0.0.1 only unless `HOST` says otherwise, a random token in the URL
(`NEW=1` changes it), only built pages and what they load, and commands need a second key, kept in a file only this user can read.

Tested with headless Chromium, Firefox and WebKit as devices (`make lab-check`; `node shared/test/lab_browsers.js stand
chromium phone` keeps some open to try things). **Not yet on a real phone or the Mac** (2026-12-23). Playwright's WebKit calls
itself Safari on a Mac. paint needs a secure context (dictionaries): not over Wi-Fi.

## A/B timing (`js/ab.js`)

```bash
node ../shared/js/ab.js -p bigmed 'node tools/tr.js {} 1500 1500' out/a.html out/b.html            # css-physics
IMG=img.json node ../shared/js/ab.js -r 3 -p haltMs 'node machine/halttime.js {} 60' a.html b.html  # js-minus-js
```

Each run is a fresh process; round r starts at variant r, so drift hits every variant alike. Read the ratio column.
Pass one page twice for the noise floor (the ratio should straddle 1.00). `-p name` takes a JSON field or the first
number after `name` in text output. (Until 2026-12-22 the ratio was the upper of the two middle ones: with two pages and
6 rounds, whichever came second read about 0.3 × the noise too slow, 0.9% at 3% noise.)

## Checks in make

The slow checks are make targets whose target is their log, so make skips a check while nothing it depends on changed
since it last passed:

| Project | Checks | Always run |
|---|---|---|
| css-physics | `smoke.sh` (= `make -k smoke N=…`): `smoke.js` per scene (posecheck's test on rain), `floatcheck.js`, `overlaycheck.js`, `grabtest.js` (frozen states), `touchcheck.js` (Chromium) or `xcheck.js` (other browsers) | `statcheck.py` |
| js-minus-js | `make l2`, `fuzz`, `fuzz-quick`, `fuzz-l3`, `l3`, `l5`, `l5-smoke`, `l5-input`, `l5-net`, `l5-nodecss`, `c2`, `c2-all` | `expect`, `l1`, `c1` |
| paint | `make test-selftest`, `make test-e2e`, `make test-touch`, `make test-drops`, `make test-zoom`, `make test-goaway` | |
| repo root | `make engine-check` | `make engine-costs` |

- **The log** is `build/<check>.<config>.log` (css-physics `out/smoke_<N>.<gen>_….<config>.log`; root
  `engine/build/`). `logged.sh` writes it only on a pass: exit 0 (the verdict, [below](#passfail)), and a line matching
  each `-p` regex and none matching an `-f` one, for a harness whose exit status doesn't carry its verdict. The log
  is dated when the check started, so a file edited while it ran re-runs it. The phony
  target then prints `up to date: … passed <time>` and the end of that log.
- **Prerequisites** are in each rule: the page or site, the harness, the suite programs. The harness is
  `$$(call deps,<script>)`: the script and every repo file it loads through `require()`, transitively (`js/deps.js`:
  relative paths, `path.join`/`path.resolve(__dirname, '…')`, `.json`, `readFileSync(path.join(__dirname, '…'))`), so
  a change to `filmstrip.js` re-runs no check that doesn't load it. Written with `$$`, it runs only for a target make
  considers (`.SECONDEXPANSION`). A file a harness starts as a process or reads by a computed path is listed by hand
  (paint's `serve.js`). **`<config>`** hashes what lives outside the repo: `runid.js`'s output, Node/Python/Playwright
  versions, the browser executable and its `--version`, and every environment variable the check's scripts, and the
  files they `require()`, read by name. So a Chrome upgrade or `BROWSER=firefox` (or `webkit`) is another target, and
  switching back finds the old pass. `<name>.<config>.id` says what a hash stands for.
- `RERUN=1` runs every check asked for. Use it for the evidence before a merge and after changing `shared/make/`, not to
  get past a failure (root `CLAUDE.md`, "Flaky tests aren't accepted"). `make -n l3` shows whether it would run; `make --debug=b l3` says which prerequisite is newer.
- **Blind spots:** files a harness reads that neither `deps.js` nor its rule lists (a computed path, a spawned
  script); inputs that aren't files (machine load). Make compares mtimes, not content: any touch re-runs a check, and a copy that keeps an old mtime (`cp -p`,
  `tar`) can hide a change. Each worktree has its own logs.

### Parallel runs

A check whose verdict can't depend on timing spreads its work over the machine; a check that measures in real time
runs alone. The physics checks measure in page time, and [make it themselves](#checks-on-issued-frames).

| Check | What runs at once | Knob (default) |
|---|---|---|
| root `make check`, `check-quick`, `test-shared` | the checks without a browser (`$(QUICK)`), each one's output printed when it ends; then `make check` runs the ones on issued frames at once (with `engine-check`), and js-minus-js's `l3`, `l5-smoke` and paint's `test` in turn | |
| js-minus-js `make test` | `l1`, `fuzz-quick`, `l2`, `c1`, once `expect` has written the outputs they compare with | |
| css-physics `smoke.sh` | the page builds (`make pages`), then the checks, 4 at once on issued frames (in turn in the other browsers), each with several pages | `JOBS` pages (half the CPUs, up to 8) |
| css-physics `talk-check`, css-fps `smoke`, `show-check`, `touch-check`, `sim-check` | on issued frames: the checks, or the page's parts, each on its own page | `JOBS`, as above |
| js-minus-js `l1`, `l2`, `fuzz-quick`, `fuzz`, `c1` | one program per worker process (`js-minus-js/tests/par.py`) | `JOBS` (every CPU) |
| js-minus-js `l3`, `fuzz-l3`, `l5`, `l5-smoke`, `l5-input` | browsers taking the next program (or editor case) off one queue | `SHARDS` (up to 6, as free memory allows) |
| paint `test-selftest` | the four hosts, each with its own server, profile and browser | `SHARDS` (4) |
| paint `test` | after the self-test, `test-e2e`, `test-touch`, `test-drops` and `test-zoom`, a browser each | `JOBS` (3) |

- **Same verdicts.** Lines print in the serial order. On the mini PC every output matched the serial run's line for
  line, timings aside: `fuzz` on all its programs, `l3` at 2–8 browsers, `l5` at 4, 6 and 8, `l5-input` and the
  self-test at 4. These verdicts compare words, console text or lights, so load can slow them, not change them; a
  fixed wait too short under load would show as a failure, and none did at 8 browsers. Each `l5` browser runs the
  initial FizzBuzz first (checked `SHARDS` times), so every program is typed after a Run, as in the serial order.
  `l5-input`'s highlight case counts frames, so it runs after the others, alone. The self-test's correct host runs
  beside the faulty ones: its all-PASS shows the waits were long enough under that load.
- **The harnesses alone default to 1** (`node tests/suite_css.js …`, `machine/ui_seq.js`): their ms columns are
  timings, and timing wants an idle machine (BENCHMARKS.md). `make l5 SHARDS=1` runs a check serially, under another
  config hash.
- **Serial, and why.** In Firefox, WebKit and Safari, and with `PUMP=0`, css-physics's and css-fps's checks run the
  physics in real time (three field pages at once ran at ~27 fps instead of ~36); they wait in physics time, but frames
  still matter to what they see. So there `smoke.sh` runs one check at a time, and nothing else should run beside it: no
  other browser job, no fuzz. paint `e2e` is one chain of dependent steps and `goaway` waits for the network to go quiet;
  `engine-costs` times the style engine.
- **Writing a real-time check that load can't fail:** wait in physics time (`waitPhys`, `until`), keep a key held as
  long as the wait it serves (css-fps `walkUntil`) rather than for a wall time of its own, and put a limit on a
  response in frames as well as in ms (a page at 10 fps is late by the clock and on time by its frames). css-fps's
  tools take `SLOW=n` (Chrome's CPU throttling: the page n times slower, the machine left alone; on issued frames, 60/n
  of them a second): a check that fails at `SLOW=5` (~30% of real time) is a flake waiting for a busy day.
- `fuzz` and `l2` share the DSL's parser variants through a disk cache (`js-minus-js/build/dslcache/`): each is
  built once per compiler version (~11 ms) and loaded by every worker (~0.1 ms). The compiler is written on
  `shared/py/cssgraph`, so a change there is a new compiler version: js-minus-js's checks depend on it (its
  Makefile's `PYSRC`), and the first run after it rebuilds the cache.

### Checks on issued frames

`js/pump.js` opens a page in chrome-headless-shell and issues its frames itself, 1/60 s of page time apart, as fast as the
machine manages. Page time stands still between them. css-physics's `smoke.sh` and `talk-check` and css-fps's `smoke`,
`show-check` and `touch-check` run so in Chrome. What it changes:

- **Load can't fail them**, or pass them: every run sees the same frames and gets the same registers, to the last digit.
  A failure is there every time, to be stepped through. They need no quiet machine, no cloud, no turn.
- **They run at once.** 3 s of page time take as long as 180 frames do, and pages don't slow each other's clock.
- **A slow machine is a setting:** `FPS=20`, or `FPS=uneven` (a fixed run of frames from 1/60 to 1/10 s).
- **So is what a page load leaves to chance:** where the clock starts between two frames, to the microsecond (`PHASE=36`;
  16 by default, one of the bad ones: a register gives each time back 2–3 µs late, as half of real loads do).

The knobs: `JOBS` (pages at once), `PUMP=0` (real time, one at a time: is it the pump?), `PUMP_NICE` (5: other work goes
first). The browser is the headless shell of the same Chrome version; without one (macOS) the checks run in real time.

To write or port a check: css-fps, `L.onFrames()` before anything else; css-physics, `onFrames()` (`tools/lib/physics.js`).
Time comes from the page: `now(t)`, `p.waitForTimeout`; `Date.now()` in the harness, or `performance.now()` around work in
the page, measures nothing here. `V.run(checks, fn, JOBS())` (`js/verdict.js`) runs them at once and prints in order.

What a compositor thread or another clock does isn't there (`pump.js`'s header has the list): smooth scrolling (a key
scrolls 40 px at once), a finger or a wheel scrolling the page, SMIL's and the gestures' timers, a song, late tiles. It
belongs in a check in real time beside the others: css-fps smoke's `walk live` and `guns live`, the show's `song`,
touchcheck's `scroll`. Its frames have found two bugs that real time hid: with smooth scrolling off, css-fps's walk was
undone (`bugs/chrome-initial-target-after-key-scroll.html`); and in a page's first second a time read back late counted
as 100 s ago, so css-fps let the arrow go and both projects stepped twice a frame.

### Offloading checks

A Claude Code Cloud VM (4 vCPUs) runs one task and nothing else. **Use it whenever this machine is too noisy for what
you're doing**: a check that is slow, times out or fails under load, a timing whose A/A ratio won't settle. Don't wait for
a quiet spell, or lock out your own other jobs: other sessions' load comes back halfway through.

```bash
python3 shared/py/offload.py css-fps-smoke            # here or there, by the load now
python3 shared/py/offload.py --cloud css-fps-smoke    # there, whatever the load
python3 shared/py/offload.py --run "cd css-fps && make page && node ../shared/js/ab.js -r 8 -p walkpass 'node tools/walkcost.js {}' out/cascade.html out/cascade.html"
```

The named checks: `css-fps-smoke`, `css-fps-show`, `css-physics-smoke`, `paint-test`. The first three run on
[issued frames](#checks-on-issued-frames): the answer is always `LOCAL`, unless you ask for `--cloud` (to spare this
machine). `--run` takes any command, from the repo root, but none with `BROWSER=firefox` or `webkit`: the VM can't
download those browsers until the environment's network settings allow `cdn.playwright.dev`
([above](#webkit-by-safari-version)).

1. `LOCAL`: run the commands it prints, one at a time. `CLOUD`: go on.
2. If it says the commit isn't on GitHub, run the `git push` it prints (to `ci/<branch>`: public, deploys nothing), then the
   same command again with the `--ref` it gives. No need to commit first, or to wait for `main` to be pushed: it makes one
   commit of your branch's own changes, uncommitted ones included, on top of the newest public commit. Commits of `main`
   that aren't on GitHub are other sessions' work and stay out of it; say so with the result. If your changes don't apply
   without them, it says that instead.
3. Create the cloud task: the RemoteTrigger tool (deferred: ToolSearch `select:RemoteTrigger`), `create`, with the printed
   JSON as the body. Do it right away: a start time that has passed is refused.
4. Go on with other work; a background `sleep` of the length it prints wakes you. Then `list_runs` with the task's id and
   `get_run_log` with the run's. The report is its last message: the commit, the browser, each check's PASS/FAIL lines (a
   `--run` command's last 20 lines) and its exit status.
5. Paste those lines as evidence, and say they came from the cloud. A cloud pass leaves no log here, so make still
   counts the check as not run.

When it says `CLOUD` by itself: CPU pressure (`/proc/pressure/cpu`, `some`, the higher of `avg10` and `avg60`) above 15%.
css-fps's physics here ran at 100% of real time at 2–8%, and at 49–59% at 21–54% (2026-12-22, seven runs of smoke's `walk`).
The limit was 40% at first, and nearly every answer was `LOCAL` (19 of 21), on a machine running at half speed.

What to expect there (2026-12-22):
- **Real-time checks:** css-fps smoke at 100% of real time in four runs of five (113–125 s) and 73% in one (174 s): the
  VMs differ. If the report's speed is well under 100%, say so with the result.
- **A/B timings:** css-fps's page against itself, 8 rounds of `walkcost.js`, both machines at once: ratio 0.97, IQR
  0.96–1.01 there; 0.94, IQR 0.85–1.27 here. Ratios only, both pages in one task: the ms are another CPU's, so don't put
  them beside numbers from this machine. The A/A still belongs in the run: 0.97 isn't 1.00.
- **paint:** `make test` passes (4/4, 14/14, 12/12), 225 s.
- **Chrome only.** Playwright's Firefox can't be downloaded there: the environment's network settings refuse `cdn.playwright.dev`.
- About 2 min on top of the check's own time: the scheduled start, the setup (10–35 s) and reading the report.

What stays here: absolute ms for BENCHMARKS.md, frame pacing, anything on a GPU, Firefox, WebKit, Safari and the Android
emulator.

A run costs plan usage (tokens, not minutes; the task's text and its echo are most of it), and a task can't be deleted from here. So one run
per question, several checks in one task when you need them all, and no loop. A pass there doesn't clear a failure here:
it says load is the cause, and the check then needs fixing ([above](#parallel-runs)).

## Pass/fail

Every check prints the same thing (`js/verdict.js`, `py/verdict.py`): one line per check, `PASS name: detail` or `FAIL
name: detail`, then a last line `PASS n/n` (exit 0) or `FAIL k of n: names` (exit 1). A check that ran no case fails
(`FAIL 0 of 0: nothing was checked`). A harness that crashes prints `FAIL harness: …` and exits 2. Diagnostic tools
that only report (no verdict) print neither. Other lines may come between (load times, what a failure got); a case
that is reported but not judged says so in its own word (`KNOWN`, `SKIP`, `WATCH`), never `PASS` or `FAIL`.

- `verdict({ quiet: true })` (`Verdict(quiet=True)`) prints only the failures before the last line: for checks of
  hundreds of programs (L1, C1, the fuzzers, the unit tests).
- `V.inOrder()` for a check whose cases finish out of order (`SHARDS`): each result prints once those before it have.
- A check made of parts prints a line per part and its own last line after the parts' (js-minus-js
  `tests/fuzz/all.sh`, the repo root's `make check` through `make/checkall.py`), so the last line is always the verdict.
- The exit status carries the verdict, so `logged.sh` needs no `-p`: a harness that crashes before its last line
  fails the check too.

## Labels in generated CSS

Every generated stylesheet is labelled, so a reader can find their way around a 2–30 MB page. The generators write
the labels through `py/csslabel.py` (stdlib only), in every build, minified ones included.

```
/* Generated by css-physics/src/gen3d.py; edit that, not this. How it works: css-physics/docs/ARCHITECTURE.md. … */
/* === Sleep and wake (#LS) ===
   which bodies are awake, and what the pointer holds */
#LS{…}
/* === Input overrides === … */
/* --- Shake --- */
@container style(--kick: 1){#L0{…}}
```

```bash
python3 shared/py/csslabel.py css-physics/out/p16.html          # the outline: line, then title (groups indented)
python3 shared/py/csslabel.py --check js-minus-js/build/*.xhtml  # exit 1 if a stylesheet has a rule before its first section
```

**Format** (`csslabel.header`, `section`, `group`)
- The **header** is a stylesheet's first line: the generator(s) that wrote it and the doc that explains it.
- A **section** (`/* === Title === */`) is a subsystem; a **group** (`/* --- Title --- */`) is a run of rules inside
  one. Two levels, no more. Either can take a one-line note, on the line below the title.
- Labels sit on their own line between top-level rules, never inside a rule's braces: harnesses parse declaration
  lists with regexes (css-physics `statcheck.py`, `cen.js`). The module refuses text that would end the comment, a
  rule or the style element (`*/`, braces, `<`, `]]>`) and newlines.
- Labels cost only bytes (a few KB per page, a few hundred per paint cell document); the CSS parser drops comments.

**What gets a label**
- Every rule sits under a section, hand-written CSS a generator inlines too (`ui3d.css`, `gen_css.py`'s `static`).
  Each generator calls `csslabel.check()` on what it writes and stops the build if a rule comes before the first
  section.
- A section per subsystem a reader would look for, named as the project's `docs/ARCHITECTURE.md` names it (state
  read-back, solver levels, read ports, lexer; paint's READ, WRITE, RETRY).
- A group where a section falls into distinct runs: by gate (grab, shake, reset), by phase (lexer, parser), or by the
  unit a reader looks up by index (`Body 3: box`, `Bank 2`). Not one label per generated rule: a hundred
  keyframes for a hundred registers are one group.
- Labels mark structure; an explanation of why a rule is written the way it is stays an ordinary comment (or in the
  generator), under the label.

**How a label reads**
- Title: a short noun phrase in the project's vocabulary, sentence case. Add the element in parentheses when the
  section hangs on one: `Sleep and wake (#LS)`, `Registers (#r0, #r1, …)`.
- Note: what the rules do, in one line. Counts only when the generator computes them (`f'{len(REGS)} registers'`),
  never typed by hand.
- Write property and element names as the generator writes them (`--now`, `#LS`). css-physics renames names in the
  whole stylesheet, labels included, so in a minified build the label reads `--E0`, `#ELS`, as the rules do.
  (ccpage5's short names work the same way.) Keyframe names are only renamed in `@keyframes` and `animation-name`:
  don't name them in labels.
- Labels are part of the output: a change to one changes the page, so rebuild and commit it as for any generator
  change (paint `site/`, js-minus-js `dist/`).

## cssdiff

`css-physics/tools/same-output.sh` says whether two builds are byte-identical, `same-meaning.py` whether they compute
the same thing; `py/cssdiff.py` says what changed, by the labels above (stdlib; brotli sizes if the module is installed).

```bash
python3 shared/py/cssdiff.py A.html B.html --html r.html          # two built pages (their linked sheets too) or .css files
python3 shared/py/cssdiff.py --project css-fps --refs main my-branch            # builds both refs, then diffs
python3 shared/py/cssdiff.py --project css-physics --refs main...my-branch      # A = the merge base, as in git diff
```

- **Output**: a summary paragraph, the sections table (rules, declarations, bytes and gzip per section; sections
  matched by title, then by the rules they hold, so a renamed one reads as renamed) and the largest families of
  changes; `--html` adds every family and every changed rule, old and new side by side, per section and group.
- **Families**: a rule is matched by sheet, enclosing at-rules and selector. Each change (rule added, removed or
  renamed; declaration added, removed or changed) is keyed by its token-level edit with digits abstracted, so a
  generator change made in 64 rules is one line: `64× changed in 64 rules: --p{0..7}_{8..15}di:{+calc(+}1 * hypot(…){+)+}`.
  An edit that only renames identifiers files under the rename (`--q{0..3}{x,y,z,t,b,h} → --wq{0..3}{x,y,z,t,b,h}`).
- **Shared names**: cssgraph's lowering numbers `--zn…` in declaration order and reuses them rule by rule, so one more
  renumbers the rest. Within each pair of matched rules, A's are renamed to B's where they compute the same thing
  (`--canon ''` turns this off); one computed differently whose number B's rule uses for something else shows as `--zn…_A`.
- **`--refs`** builds each ref in a temporary `git worktree add --detach` (removed afterwards) with the project's build
  command, without make (no `node_modules` needed): css-fps `PLAIN=1 src/build.py`, css-physics `COUNTS=16 PLAIN=1
  src/build3d.py` (readable names: minified ones renumber on any change), js-minus-js `mkimage.py` + `UI=1 gen_css.py`.
  `--build CMD --out PAGE` for anything else. Builds are cached by tree hash and command in `--cache` (default
  `$CSSDIFF_CACHE`, else `$TMPDIR/cssdiff`). A build takes 2–7 s (css-fps, css-physics), 20–25 s (js-minus-js); the
  diff 2 s for 2–3 MB, about 15 s for js-minus-js's 21 MB.
- A report, not a check: exit 0 either way (`--exit-code` exits 1 when the CSS differs).

## Changing shared code

Run `make check` at the repo root (`RERUN=1 make check` for the evidence before a merge): `make test-shared`,
js-minus-js `make test`, css-physics `make statcheck N=16` and `make test`, all at once (`make check-quick` stops here);
then css-physics `bash tools/smoke.sh 16`, `make talk-check` and `make invariants`,
css-fps `make smoke`, `show-check`, `touch-check`, `sim-check` and `invariants`, `make engine-check`, at once too, on issued frames; then js-minus-js
`make l3` and `make l5-smoke` and paint `make test`, one after another; and a PASS/FAIL line each. 4 to 5 minutes on the mini PC, 6 to 13 on a cloud VM (they differ by 2x). A check whose harness doesn't load the
file you changed stays up to date (`deps.js`); `RERUN=1` runs it anyway. A change to `csslabel.py`'s output
changes every project's pages: rebuild paint's `site/` and js-minus-js's `dist/`. For measurement code (`trace.js`, `page.js`, the
profiles), compare old against new on the same pages with `ab.js`.
