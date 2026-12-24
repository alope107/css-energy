// lib.js: harness helpers for the game's pages (harness only: the pages never run script)
const B0 = require('../../shared/js/browser.js').profile('physics');
const O = require('../../css-physics/tools/lib/orient.js');
// GPU=1: GPU compositing on SwiftShader (as a real Chrome with a GPU draws) instead of the profile's software
// compositing; some drawing bugs show only there (a crossing's dropped faces, flat-filled windows)
const GPU_ARGS = ['--no-sandbox', '--no-proxy-server', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
  ...(process.env.GPU_ARGS ? process.env.GPU_ARGS.split(' ') : [])];     // (GPU_ARGS: more, e.g. --force-gpu-mem-available-mb=96)
// BROWSER=lab: every browser that has the device lab's page open (`make lab` at the repo root; ../../shared/js/lab.js), each in turn:
// for the tools that only start the page somewhere (openAt) and read it. Keys, the mouse and CDP are refused when used.
const LAB = process.env.BROWSER === 'lab' ? require('../../shared/js/lab.js') : null;
const B1 = LAB ? {...B0, launch: () => LAB.launch()} : process.env.GPU === '1' ? {...B0, launch: (o = {}) => B0.launch({args: GPU_ARGS, ...o})} : B0;
// BROWSER=firefox: Playwright's Firefox (162+: the page needs typed arithmetic, and Firefox before 161/162 doesn't
// re-match style queries after an animation; ../../bugs/README.md). FIREFOX=/path picks the build, else the newest
// in ~/pw166/browsers (Playwright 1.66's Firefox 162, installed beside the image's: PLAYWRIGHT_BROWSERS_PATH=~/pw166/browsers
// PLAYWRIGHT_SKIP_BROWSER_GC=1 npx playwright@1.66.0 install firefox), else the image's (157: too old, a warning).
// css-physics's Playwright (1.64) drives it. No CDP: hold() sends Playwright key events; the tools that trace or
// screencast stay Chromium's. Firefox samples the view timelines once per frame: one physics step a frame (STEPS).
// BROWSER=webkit: Playwright's WebKit, or with WEBKIT=26.4 … the build that stands for that Safari (../../shared/js/webkit.js).
// Not a supported browser: the page runs there on the fallbacks written for Firefox (docs/ARCHITECTURE.md §7 lists what
// works). One step a frame there too, and no CDP.
const FIREFOX = process.env.BROWSER === 'firefox', WEBKIT = process.env.BROWSER === 'webkit';
const STEPS = FIREFOX || WEBKIT || LAB && LAB.engine() !== 'chromium' ? 1 : 2;
// SLOW=n: the page's main thread n times slower (Chromium's CPU throttling), as on a loaded machine, without loading
// this one: a check that fails at SLOW=4 is a flake waiting for a busy day
const SLOW = +(process.env.SLOW || 1);
function firefoxPath() {
  if (process.env.FIREFOX) return process.env.FIREFOX;
  const fs = require('fs'), path = require('path'), dir = path.join(require('os').homedir(), 'pw166', 'browsers');
  const own = fs.existsSync(dir) ? fs.readdirSync(dir).filter(d => /^firefox-\d+$/.test(d)).sort((a, b) => b.split('-')[1] - a.split('-')[1])
    .map(d => path.join(dir, d, 'firefox', 'firefox')).find(f => fs.existsSync(f)) : undefined;
  return own || require('../../shared/js/browser.js').imageBrowser('firefox');
}
const FF = {...B1, launch: async (o = {}) => {
  const pw = require(require.resolve('playwright', {paths: [__dirname, require('path').join(__dirname, '../../css-physics')]}));
  const b = await pw.firefox.launch({headless: o.headless !== false, executablePath: firefoxPath(),
                                     firefoxUserPrefs: {'layout.css.scroll-driven-animations.enabled': true}});
  if (parseFloat(b.version()) < 162) console.error(`lib.js: Firefox ${b.version()} (the page needs 162+)`);
  return b;
}};
let B = WEBKIT ? {...B1, launch: require('../../shared/js/webkit.js').launch} : FIREFOX ? FF : B1;
// onFrames(), called first by a check: its pages run on frames the harness issues (../../shared/js/pump.js), 60 to a second
// of page time, not on the wall clock: the same registers at any load, and JOBS() checks at once. Not in Firefox, WebKit or the lab, with
// GPU=1 or PUMP=0: there it's real time, one check at a time, and the same check has to pass in both. What has to stay on
// the wall clock (a trace, a cost, a song) doesn't call it. FPS=20 (or uneven) issues them as a slow machine draws them,
// SLOW=n at 60 / n
const P = require('../../shared/js/pump.js');
let ONFRAMES = false;
function onFrames() { if (!FIREFOX && !WEBKIT && !LAB && process.env.GPU !== '1' && P.available()) { ONFRAMES = true; B = {...B0, launch: o => P.launch(o)}; } return ONFRAMES; }
const JOBS = () => (ONFRAMES ? P.JOBS() : 1);
const FPS = () => (SLOW > 1 && !process.env.FPS ? {fps: Math.max(10, 60 / SLOW)} : {});
// (ms on the page's clock: page time on frames, else the wall's)
const now = t => (t.p.now ? t.p.now() : Date.now());

// every browser (or, with opts.browser, every page) open() and openParts() made, until closed: closeAll() closes what
// a failed check left open. own(fn): fn() with a set of its own, closed after it (checks that run at once)
const OWN = new (require('async_hooks').AsyncLocalStorage)(), all = new Set();
const live = () => OWN.getStore() || all;
const track = b => { const set = live(); set.add(b); const close = b.close.bind(b); b.close = async () => { set.delete(b); await close(); }; return b; };
async function closeAll() { for (const b of [...live()]) await b.close().catch(() => {}); }
const own = fn => OWN.run(new Set(), async () => { try { return await fn(); } finally { await closeAll(); } });

// one browser for many pages (smoke: a launch is ~0.9 s, a new page ~0.5 s); browser() relaunches it if it died.
// Pass it as open()'s opts.browser: the page gets its own context (no state shared with the last check's page) and
// t.b.close() closes only that.
// shared({live: true}): in real time though the check runs on frames, as open()'s opts.live (give open() both)
function shared(o = {}) {
  let b = null;
  return {browser: async () => (b && b.isConnected() ? b : (b = await (o.live && !FIREFOX ? B1 : B).launch())), close: async () => { if (b) await b.close().catch(() => {}); b = null; }};
}
const info = p => p.evaluate(() => { const m = document.documentElement.outerHTML.match(/<!--BODYINFO (.*?)-->/); return m && JSON.parse(m[1]); });
const VIEW = opts => ({...(opts.page || {viewport: opts.viewport || {width: 960, height: 540}}), ...(ONFRAMES && !opts.live && {...(opts.fps && !process.env.FPS && {fps: opts.fps}), ...FPS()})});
// (opts.launch: the browser's launch options, e.g. {extraArgs: [...]}, when open() launches one. opts.live: in real time
// though the check runs on frames, for what is on another clock: a song. opts.fps: frames a second of page time, 60; at
// 30 each has two physics steps, so a long sequence takes half the frames)
async function launchFor(opts) { return opts.browser ? [opts.browser, null] : (b => [b, b])(track(await (opts.live && !FIREFOX ? B1 : B).launch(scaled(opts)))); }
// (a desktop page at 2x: Playwright's deviceScaleFactor changes only what the page is told, devicePixelRatio, and Chrome goes on
// drawing at 1x. Its own flag makes it draw at 2x, so the tools that ask for a Mac's scale get it)
function scaled({page = {}, launch}) {
  const k = page.deviceScaleFactor; if (!(k > 1) || page.isMobile || FIREFOX || WEBKIT || LAB) return launch;
  return {...launch, extraArgs: [`--force-device-scale-factor=${k}`, ...((launch || {}).extraArgs || [])]};
}
// (the playtest page opens on its start screen, reset held until "play" (src/lcss.html): the checks want the game, so
// it's checked here, the box left empty (the page's own level), unless opts.startScreen; #app keeps its autofocus)
async function handle(p, own, extra = {}, opts = {}) {
  const b = own || track({close: () => p.context().close()});
  if (!opts.startScreen) await p.evaluate(() => { const c = document.getElementById('ptgo'); if (c) c.checked = true; });
  const cdp = FIREFOX || WEBKIT ? null : await p.context().newCDPSession(p);
  if (SLOW > 1 && cdp && !(ONFRAMES && !opts.live)) await cdp.send('Emulation.setCPUThrottlingRate', {rate: SLOW});
  return {b, p, cdp, info: await info(p), ...extra};
}

async function open(page, opts = {}) {
  const [br, own] = await launchFor(opts);
  return handle(await B.open(br, page, VIEW(opts)), own, {}, opts);
}

// the page with changed start values (#INI: every body's start state, the portals, the facing; names without the
// dashes, e.g. {ix6: -420, isc6: 0, iPAs: 1}; an orientation as a quaternion, iqw6 … iqz6), from a temporary copy beside it; then as open()
async function openAt(page, ini, opts = {}) {
  const fs = require('fs'), path = require('path');
  const set = (s, k, v) => { const r = new RegExp(`--${k}:[^;}]*`); if (!r.test(s)) throw new Error(`openAt: no --${k} in #INI`); return s.replace(r, `--${k}:${v}`); };
  const src = fs.readFileSync(page, 'utf8');
  ini = O.startValues(ini);
  const html = src.replace(/#INI\{[^}]*\}/, s => Object.entries(ini).reduce((s, [k, v]) => set(s, k, v), s));
  const tmp = path.join(path.dirname(page), `_at${process.pid}_${Date.now() % 1e6}.html`);
  fs.writeFileSync(tmp, html);
  try { return await open(tmp, opts); } finally { fs.unlinkSync(tmp); }
}

// open the page as a slow network or a loaded machine's parser delivers it: over HTTP in two parts, pause ms (of the page's
// clock) apart, split
// `slot` slots into the gun wheel's slots (the parser stops there). Returns open()'s handle, plus srv (closed with the
// page).
async function openParts(page, slot, pause = 500, opts = {}) {
  const fs = require('fs');
  const html = fs.readFileSync(page), s = html.indexOf('<i class="sl"></i>');
  if (s < 0) throw new Error('openParts: no gun wheel slots in ' + page);
  const at = s + '<i class="sl"></i>'.length * slot;
  let rest; const came = new Promise(res => { rest = res; });
  const srv = await require('../../shared/js/serve.js').serve({handler: (q, r) => { r.writeHead(200, {'content-type': 'text/html; charset=utf-8'});
    r.write(html.subarray(0, at)); rest(() => r.end(html.subarray(at))); }});
  const [br, own] = await launchFor(opts);
  const p = await br.newPage(VIEW(opts));
  await p.goto(srv.url, {waitUntil: 'commit'});
  await p.waitForTimeout(pause); (await came)(); await p.waitForLoadState('load');
  const t = await handle(p, own, {srv}, opts);
  const close = t.b.close.bind(t.b);
  t.b.close = async () => { await close(); srv.close(); };
  return t;
}

// Waiting in physics time, not wall time: the engine runs at most two 1/60 s steps a frame, so on a loaded machine (a
// slow page) a second of physics takes longer than a second. A clock in the page adds min(frame time, 2/60 s) each
// frame: physics seconds, near enough. It runs only while a wait does (harness only): left running, its per-frame
// callback shifted smoke's timing enough to fail a check 1 run in 2.
// (the page's step rate: BODYINFO's RATE, gen.py; pages from before it was there ran at 90)
const rateOf = t => (t.info && t.info.consts && t.info.consts.RATE) || 90;
// (the sleep counter's top: asleep above SLEEP_K + 0.5: 30 at RATE 60, 45 at 90)
const sleepK = t => (t.info && t.info.consts && t.info.consts.SLEEP_K) || 45;
const clockStart = t => t.p.evaluate(([steps, rate]) => { const c = window.__pc = {pt: 0, on: true, steps}; let last = performance.now();
  const f = () => { if (!c.on) return; const n = performance.now(); c.pt += Math.min(n - last, c.steps * 1000 / rate) / 1000; last = n; requestAnimationFrame(f); };
  requestAnimationFrame(f); }, [STEPS, rateOf(t)]);
const clockStop = p => p.evaluate(() => { if (window.__pc) window.__pc.on = false; }).catch(() => {});
// wait sec of physics time
async function waitPhys(t, sec) {
  await t.p.evaluate(([sec, steps, rate]) => new Promise(res => { let pt = 0, last = performance.now();
    const f = () => { const n = performance.now(); pt += Math.min(n - last, steps * 1000 / rate) / 1000; last = n; if (pt >= sec) res(); else requestAnimationFrame(f); };
    requestAnimationFrame(f); }), [sec, STEPS, rateOf(t)]);
}
// poll fn() (async, harness side) every `every` ms until it returns something truthy (returned) or sec of physics time
// have passed (null)
async function until(t, fn, sec, every = 40) {
  await clockStart(t);
  try {
    for (;;) { const v = await fn(); if (v) return v; if (await t.p.evaluate(() => window.__pc.pt) >= sec) return null; await t.p.waitForTimeout(every); }
  } finally { await clockStop(t.p); }
}
// wait until the room is at rest: every body asleep (sleep counter at its top, > SLEEP_K + 0.5: 30.5 at RATE 60) and
// the player not falling, 3 frames in a row (not a fixed wait, which a loaded machine outruns); a fresh page takes
// ~0.9 s (30 frames). Returns ms, or null after timeout ms.
async function ready(t, timeout = WEBKIT ? 60000 : 15000) {
  const n = t.info.bodies.length;
  return t.p.evaluate(([n, timeout, sk]) => new Promise(res => { const s = getComputedStyle(document.getElementById('LS')), T0 = performance.now(); let k = 0;
    const f = () => { const g = r => +s.getPropertyValue('--' + r);
      k = Array.from({length: n - 1}, (_, i) => g('SC' + (i + 1))).every(v => v > sk + 0.5) && Math.abs(g('VY0')) < 1 ? k + 1 : 0;
      if (k >= 3) return res(Math.round(performance.now() - T0));
      if (performance.now() - T0 > timeout) return res(null);
      requestAnimationFrame(f); };
    requestAnimationFrame(f); }), [n, timeout, sleepK(t)]);
}

// the engine's state from #LS: registers by name (and the pointer, sx and sy, from #LT, which works a tap's out)
async function state(p, names) {
  return p.evaluate(ns => {
    const [s, t] = ['LS', 'LT'].map(id => getComputedStyle(document.getElementById(id)));
    return Object.fromEntries(ns.map(n => [n, parseFloat((/^s[xy]$/.test(n) ? t : s).getPropertyValue('--' + n))]));
  }, names);
}

// hold a key for ms as a keyboard does: one keydown, the OS's repeat delay (opts.delay, default 500 ms; 0: repeats from
// the start), then autorepeats at 30 Hz (opts.rate), then keyup. ' ' is Space; a letter or digit types its character
// into the focused field, as a keyboard's does. opts.ctl: an object whose .stop = true releases the key early.
const VK = {' ': 32, Enter: 13, ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39};
const keyev = (key) => {
  if (key === 'Enter') return {key, code: 'Enter', windowsVirtualKeyCode: 13, text: '\r'};     // (its keypress clicks the button)
  const ch = key.length === 1;
  return {key, code: key === ' ' ? 'Space' : /^[0-9]$/.test(key) ? 'Digit' + key : ch ? 'Key' + key.toUpperCase() : key,
          windowsVirtualKeyCode: VK[key] || key.toUpperCase().charCodeAt(0), text: ch ? key : undefined};
};
async function hold(t, key, ms, opts = {}) {
  const delay = opts.delay === undefined ? 500 : opts.delay, every = opts.rate ? 1000 / opts.rate : 33;
  const e = keyev(key);
  const send = !t.cdp ? (type => type === 'up' ? t.p.keyboard.up(key) : t.p.keyboard.down(key))     // (Firefox, WebKit: a second down is a repeat)
    : (type, rep) => t.cdp.send('Input.dispatchKeyEvent', Object.assign({}, e, {type: type === 'up' ? 'keyUp' : e.text ? 'keyDown' : 'rawKeyDown', autoRepeat: !!rep},
                                                                       type === 'up' ? {text: undefined} : {}));
  await send('down');
  const t0 = now(t);
  if (delay) await t.p.waitForTimeout(Math.min(delay, ms));
  // (no repeats when the hold is no longer than the delay: a timer back a ms early sent one, and Enter picked two guns)
  // (on issued frames time passes a frame at a time: at 4 a second a keyboard repeats 8 times in one)
  for (let n = 0; delay < ms && now(t) - t0 < ms && !(opts.ctl && opts.ctl.stop);) {
    const due = t.p.pump ? (now(t) - t0 - delay) / every : n;
    do { await send('down', true); n++; } while (n <= due);
    await t.p.waitForTimeout(every);
  }
  await send('up');
}
// the state in the first frame that test(state, arg) is true of, or null after sec of physics time: looked at in the page on
// every frame, for something that passes by. until() reads 40 ms or more apart, and a box thrown out of a portal at
// 1,230/s was 100 units past it between two reads. (test runs in the page: it sees its two arguments only)
async function seen(t, names, test, arg, sec) {
  return t.p.evaluate(([names, src, arg, sec, steps, rate]) => new Promise(res => {
    const test = (0, eval)('(' + src + ')'), ls = getComputedStyle(document.getElementById('LS')); let pt = 0, last = performance.now();
    const f = () => { const n = performance.now(); pt += Math.min(n - last, steps * 1000 / rate) / 1000; last = n;
      const s = Object.fromEntries(names.map(n => [n, parseFloat(ls.getPropertyValue('--' + n))]));
      if (test(s, arg)) res(s); else if (pt >= sec) res(null); else requestAnimationFrame(f); };
    f(); }), [names, String(test), arg, sec, STEPS, rateOf(t)]);
}
// hold an arrow until fn() returns something truthy (returned) or sec of physics time have passed (null). The key stays
// down as long as the wait does: with a wall-time limit of its own (15 or 30 s) it was let go under way on a slow page.
async function walkUntil(t, key, fn, sec, every = 40) {
  const ctl = {}, walk = hold(t, key, 1e9, {ctl, rate: 10});
  try { return await until(t, fn, sec, every); } finally { ctl.stop = true; await walk.catch(() => {}); }
}
// a tap: one keydown, held ms (a person's tap is ~80 ms: one sent with no gap falls between two frames), keyup
async function tap(t, key, ms = 80) { await hold(t, key, ms, {delay: ms}); if (WEBKIT) await frames(t.p, 4); }     // (WebKit: 3 to 20 fps here; a wait in ms ends before the frame that shows it)
// one notch of the mouse wheel over the game (dy > 0: down, the next gun), with the pointer at the arena's centre
// (opts.stay: where it is, so the look doesn't move)
async function wheel(t, dy = 100, opts = {}) {
  if (!opts.stay) { const A = await arena(t); await t.p.mouse.move(A.cx, A.cy); }
  await t.p.mouse.wheel(0, dy); await t.p.waitForTimeout(350); if (WEBKIT) await frames(t.p, 4);
}

// pick gun w (0 tractor, 1 portal A, 2 portal B) with wheel notches, each waiting for the gun to change (on a loaded
// page the change lands a frame or more late, and a check right after the notch sent one notch too many). Throws if it
// can't.
async function gun(t, w) {
  for (let k = 0; k < 4; k++) {
    const g0 = (await state(t.p, ['WP'])).WP; if (g0 === w) return;
    await wheel(t, 100);
    for (let j = 0; j < 25 && (await state(t.p, ['WP'])).WP === g0; j++) await t.p.waitForTimeout(40);
  }
  const g = (await state(t.p, ['WP'])).WP; if (g !== w) throw new Error(`couldn't pick gun ${w} (gun ${g})`);
}

// record the player every frame from inside the page (rAF; harness only): [ms, X0, Z0, yt, and the keyboard as the page has
// seen it by then: the last keydown's ms, how many, the keyup's ms (null: none); the root's scroll, x and y: what the arrows move]
async function startLog(p) {
  await p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const log = window.__log = []; const t0 = performance.now();
    let down = null, n = 0, up = null;
    const key = e => { if (window.__log !== log) { for (const k of ['keydown', 'keyup']) removeEventListener(k, key, true); return; }
      if (e.type === 'keyup') up = performance.now() - t0; else { down = performance.now() - t0; n++; } };
    for (const k of ['keydown', 'keyup']) addEventListener(k, key, true);
    const f = () => { if (window.__log !== log) return; log.push([Math.round(performance.now() - t0), ...['X0', 'Z0', 'yt'].map(n => parseFloat(s.getPropertyValue('--' + n))), down, n, up, scrollX, scrollY]); requestAnimationFrame(f); };
    requestAnimationFrame(f); });
}
async function stopLog(p) { return p.evaluate(() => { const l = window.__log; window.__log = null; return l; }); }

// the arena's box and its scale (page px per view px)
async function arena(t) {
  const c = t.info.consts;
  const r = await t.p.evaluate(() => { const b = document.querySelector('.arena').getBoundingClientRect(); return [b.left, b.top, b.width]; });
  return {left: r[0], top: r[1], u: r[2] / c.VW, cx: r[0] + r[2] / 2, cy: r[1] + r[2] * c.VH / c.VW / 2};
}

// the look now: the eye (EYE above the player's centre, plus the offset a portal left, easing back; below the
// ceiling), yaw (YT + YP), pitch (PT) and roll (RL, easing back after a portal); the cursor's place is no part of it
async function look(t) {
  const c = t.info.consts;
  const st = await state(t.p, ['X0', 'Y0', 'Z0', 'yt', 'PT', 'RL', 'OX', 'OY', 'OZ']);
  const o = k => st[k] || 0;
  return {eye: [st.X0 + o('OX'), Math.max(st.Y0 - c.EYE + o('OY'), -c.CEIL + 4), st.Z0 + o('OZ')], yt: st.yt, yaw: st.yt, pitch: st.PT, roll: o('RL')};
}

// world point -> page px, through the camera as it is now: [x, y, in front]
async function project(t, pt) {
  const c = t.info.consts, L = await look(t), A = await arena(t);
  const r = pt.map((v, k) => v - L.eye[k]);
  const cy = Math.cos(L.yaw), sy = Math.sin(L.yaw), cp = Math.cos(L.pitch), sp = Math.sin(L.pitch);
  const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy;
  const y1 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
  const cr = Math.cos(L.roll), sr = Math.sin(L.roll), x2 = x1 * cr - y1 * sr, y2 = x1 * sr + y1 * cr;
  const P = +c.PERSP;
  return [A.cx + x2 * P / -z2 * A.u, A.cy + y2 * P / -z2 * A.u, z2 < 0];
}

// wait n frames of the page (rAF)
const frames = (p, n) => p.evaluate(n => new Promise(r => { let k = 0; (function f() { if (++k > n) r(); else requestAnimationFrame(f); })(); }), n);

// the page px to put the cursor at to aim at world point pt (the aim is the ray through the cursor). A point outside
// the screen's middle (behind, or where the turning zones are) is first brought into it: the cursor hovers the zone on
// its side (left/right turns, top/bottom tilts) until it is. Throws if it can't.
async function aim(t, pt) {
  const c = t.info.consts, A = await arena(t), mx = c.VW / 2 - c.ZX - 15, my = c.VH / 2 - c.ZY - 15;
  let turned = false;
  for (let k = 0; k < 80; k++) {
    const [x, y, front] = await project(t, pt);
    const sx = (x - A.cx) / A.u, sy = (y - A.cy) / A.u;
    if (front && Math.abs(sx) < mx && Math.abs(sy) < my) {
      if (!turned) return [x, y];
      // settled? (on a slow page the last hover of a zone still turns the view a frame or two after the cursor left
      // it, as face() knows: a shot at (150, 0, 100) landed at (-330, -150), by the block)
      let a = await look(t);
      // (3 frames apart, not a fixed time: a slow page's frame can outlast it, and two reads with no frame between
      // them look settled)
      for (let j = 0; j < 20; j++) { await frames(t.p, 3); const b = await look(t); if (Math.abs(b.yt - a.yt) < 1e-3 && Math.abs(b.pitch - a.pitch) < 1e-3) break; a = b; }
      turned = false; continue;
    }
    turned = true;
    let zx = 0, zy = 0;
    if (!front) { const L = await look(t), d = pt.map((v, i) => v - L.eye[i]); zx = Math.sign((((Math.atan2(d[0], -d[2]) - L.yt) % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI) - Math.PI) || 1; }
    else { if (Math.abs(sx) >= mx) zx = Math.sign(sx); if (Math.abs(sy) >= my) zy = Math.sign(sy); }
    // into the zone, a third of the way (a moderate speed), then look again
    await t.p.mouse.move(A.cx + zx * (c.VW / 2 - c.ZX / 1.5) * A.u + (zx ? 0 : sx * A.u), A.cy + zy * (c.VH / 2 - c.ZY / 1.5) * A.u + (zy ? 0 : sy * A.u * 0));
    await t.p.waitForTimeout(80);
    await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(40);
  }
  throw new Error(`can't aim at ${pt}`);
}
// turn the view (hovering the side zones) until world point pt is straight ahead (within tol view px of the middle),
// so walking goes at it; the cursor ends in the middle. Returns the cursor px that aims at it.
async function face(t, pt, tol = 6) {
  const c = t.info.consts, A = await arena(t);
  for (let k = 0; k < 200; k++) {
    const [x, , front] = await project(t, pt);
    const sx = (x - A.cx) / A.u;
    if (front && Math.abs(sx) < tol) {
      // settled? (on a slow page the last hover of a zone still turns the view a frame or two after the cursor left it)
      await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(300);
      const [x2, , f2] = await project(t, pt);
      if (f2 && Math.abs((x2 - A.cx) / A.u) < tol) return aim(t, pt);
      continue;
    }
    let dir;
    if (!front) { const L = await look(t), d = pt.map((v, i) => v - L.eye[i]); dir = Math.sign((((Math.atan2(d[0], -d[2]) - L.yt) % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI) - Math.PI) || 1; }
    else dir = Math.sign(sx);
    // deeper into the zone the further off it is: fast far away, a crawl close by
    const depth = front ? Math.min(1, 0.1 + Math.abs(sx) / 400) : 1;
    await t.p.mouse.move(A.cx + dir * (c.VW / 2 - c.ZX + 10 + depth * (c.ZX - 15)) * A.u, A.cy);
    await t.p.waitForTimeout(front && Math.abs(sx) < 60 ? 30 : 70);
    await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(30);
  }
  throw new Error(`couldn't face ${pt}`);
}

// a press of about ms at page px (x, y): moves there first so the hover cell (the aim) is up to date
async function click(t, x, y, ms = 120) {
  await t.p.mouse.move(x, y);
  await t.p.waitForTimeout(80); await frames(t.p, 2);     // (2 frames too: a slow page's frame outlasts 80 ms)
  await t.p.mouse.down();
  await t.p.waitForTimeout(ms);
  if (FIREFOX || WEBKIT) await frames(t.p, 2);     // (Firefox near a portal, WebKit anywhere: a frame can outlast the press, which CSS then never sees)
  await t.p.mouse.up();
  await t.p.waitForTimeout(60);
}

// press a page element (a weapon slot, reset) by selector
async function press(t, sel, ms = 120) {
  const r = await t.p.evaluate(s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }, sel);
  await click(t, r[0], r[1], ms);
}

// the game starts with no portals: the checks that need a pair open with these, for
// openAt() (#INI's y points down). TWO: the lab's (A on the left wall, B on the back wall); ROOMS_TWO: rooms'
const TWO = {iPAs: 3, iPAx: -560, iPAy: -80, iPAz: 40, iPBs: 5, iPBx: 260, iPBy: -80, iPBz: -560};
const ROOMS_TWO = {iPAs: 5, iPAx: -200, iPAy: -80, iPAz: -900, iPBs: 4, iPBx: 1200, iPBy: -80, iPBz: 450};

// the clipboard, in either browser: setClip(page, text) writes it (Chromium: with the permission granted; Firefox gives
// navigator.clipboard to a user activation only, so a click on a harness button writes it), for a real paste after
// (Control+v). copied(page) is what Control+c just copied: the clipboard in Chromium; in Firefox, which shows a paste
// menu for a read, the selection it copied (what a copy takes: hidden spans aren't in it either)
async function setClip(p, text) {
  if (!FIREFOX) { await p.context().grantPermissions(['clipboard-read', 'clipboard-write']).catch(() => {}); return p.evaluate(s => navigator.clipboard.writeText(s), text); }
  await p.evaluate(s => {
    const b = document.createElement('button'); b.id = 'harness-clip';
    b.style.cssText = 'position:fixed;left:0;top:0;width:8px;height:8px;z-index:2147483647;opacity:0';
    b.onclick = () => navigator.clipboard.writeText(s).then(() => { b.dataset.done = 'ok'; }, e => { b.dataset.done = String(e); });
    document.body.append(b);
  }, text);
  await p.click('#harness-clip');
  const r = await p.waitForFunction(() => document.getElementById('harness-clip').dataset.done).then(h => h.jsonValue());
  await p.evaluate(() => document.getElementById('harness-clip').remove());
  if (r !== 'ok') throw new Error('setClip: ' + r);
}
async function copied(p) {
  if (FIREFOX) return p.evaluate(() => String(getSelection()));
  await p.context().grantPermissions(['clipboard-read', 'clipboard-write']).catch(() => {});
  return p.evaluate(() => navigator.clipboard.readText());
}

module.exports = {onFrames, JOBS, own, now, get B() { return B; }, rateOf, sleepK, setClip, copied, FIREFOX, WEBKIT, STEPS, TWO, ROOMS_TWO, open, openAt, openParts, shared, closeAll, waitPhys, until, ready, frames, state, hold, tap, wheel, gun, startLog, stopLog, arena, look, project, aim, face, click, press, walkUntil, seen};
