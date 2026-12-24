// pump.js — pages whose clock is their frames (harness only). Chrome draws no frame of its own here: the harness issues
// each one (chrome-headless-shell's begin-frame control), 1/60 s of page time apart, as fast as the machine manages. So
//   - a check sees the same frames on an idle machine and on a loaded one, and the same registers to the last digit;
//   - many checks can run at once, and one that waits 3 s of page time takes as long as its 180 frames do (0.4–1.6 s).
// Page time moves only while every flow of the harness is waiting: for a time (p.waitForTimeout), for something in the
// page (an evaluate whose promise needs frames), for a mouse move to land (Chrome hands those over with a frame).
// Everything else (reading the state, a key, a button) takes no page time, however slow the machine.
//   const P = require('../../shared/js/pump.js');
//   if (P.available()) { const b = await P.launch(); const p = await b.newPage({viewport}); await p.goto(url); … }
// b is a Playwright browser and p a Playwright page: what the harness calls on them goes through the page's clock. p.now()
// is the page time (ms); use it for Date.now(). p.pump.frames(n) issues n frames; p.pump.fps = 20 draws them as a slow
// machine would, 1/20 s apart, p.pump.fps = 'uneven' as a loaded one (a fixed sequence of short and long ones).
// The frames' rate and the clock's phase (Pump.start) for a whole run: FPS=20, FPS=uneven, PHASE=36.
// What isn't on this clock:
//   - Blink's timers: SMIL's wake-ups, a tap's :active, the browser's gesture timers run in real time. {paced: true} (a
//     context or page option) never lets the page's time run ahead of the real one, so none comes late: as slow as real
//     time, still safe under load. (Virtual time would move those timers too: 2 more messages a frame, a third more time,
//     and runs that differed.)
//   - media (a song), and anything drawn: a frame here runs script, style, layout and paint, and draws nothing.
//     p.screenshot() draws what it needs. Raster is awaited in this mode, so a late tile never shows.
//   - touch: a finger's event takes a frame that is drawn to reach the page (a move two), as slow as the page draws in
//     software. Don't await it to keep a pace: events sent together arrive together. A finger that scrolls the page
//     scrolls nothing here (that's the compositor's too).
//   - the wheel. Chrome's compositor scrolls a notch, from what it last drew, and a frame that waits for it can hang. Here
//     p.mouse.wheel() scrolls what the wheel would (the nearest scroller under the pointer that can still go that way) from
//     the main thread, at once. A check of the real wheel belongs in real time (css-fps's smoke.js guns).
// The scrolling and the animations a compositor thread would run are on the main thread here.
const os = require('os');
const B = require('./browser.js').profile('pump');

// (PUMP=0: none, the checks run in real time as they do in the other browsers)
const available = () => (process.env.PUMP === '0' ? null : B.shell());

const FIRST = 1e6;      // the first frame's time in the document, ms
const immediate = () => new Promise(r => setImmediate(r));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const mono = () => Number(process.hrtime.bigint()) / 1e6;      // (Chrome's own clock: CLOCK_MONOTONIC)

// An uneven machine: frame lengths in 1/60 s (mean 1.75: 34 fps, up to 100 ms), the same sequence every time
const UNEVEN = [1, 1, 2, 1, 1, 3, 1, 1, 1, 2, 6, 1, 1, 2, 1, 4, 1, 1, 2, 1, 1, 1, 3, 1, 2, 1, 4, 1];

// What a page function returns, through JSON: NaN, ±Infinity, -0 and undefined kept (returnByValue makes them null)
const PACK = `(v=>{const m='\\u0001';return JSON.stringify(v,(k,x)=>typeof x==='number'?(x!==x?m+'NaN':x===1/0?m+'Inf':x===-1/0?m+'-Inf':Object.is(x,-0)?m+'-0':x):x===undefined?m+'undef':x)})`;
const SPECIAL = { NaN: NaN, Inf: Infinity, '-Inf': -Infinity, '-0': -0 };
const unpack = s => {
  if (s === undefined) return undefined;
  const v = JSON.parse(s), fix = x => {
    if (typeof x === 'string' && x[0] === '\u0001') return SPECIAL[x.slice(1)];
    if (Array.isArray(x)) return x.map(fix);
    if (x && typeof x === 'object') { for (const k of Object.keys(x)) x[k] = fix(x[k]); }
    return x;
  };
  return fix(v);
};
// (a handle in the argument goes through Playwright)
const plain = a => a === undefined || a === null || typeof a !== 'object' ? typeof a !== 'function'
  : Array.isArray(a) ? a.every(plain) : [Object.prototype, null].includes(Object.getPrototypeOf(a)) && Object.values(a).every(plain);

class Pump {
  constructor(cdp, { fps = 60, paced = false, phase = 0 } = {}) {
    this.cdp = cdp; this.fps = fps; this.paced = paced; this.phase = phase;
    this.n = 0;                 // frames issued
    this.t = 0;                 // page time, ms since the first frame
    this.waiting = new Set();   // {due} a time, {op: 'now' | 'frame' | 'either' | 'touch'} an operation in flight
    this.version = 0;           // changes whenever a flow starts to wait or an operation ends
    this.base = null;           // the first frame's time on Chrome's clock; null: no frames yet (the page is loading)
    this.running = false; this.error = null; this.inFrame = null;      // (inFrame: the frame being issued, a promise)
  }

  // ---- what the harness waits for
  wait(ms) {
    if (this.error) return Promise.reject(this.error);
    return new Promise((resolve, reject) => { this.waiting.add({ due: this.t + ms, resolve, reject }); this.version++; this.kick(); });
  }
  // an operation: 'now' ends without a frame (a key, a button), 'frame' needs one (a mouse move), 'either' isn't known
  // (an evaluate: the page's answer comes back in order, so one look after it was sent tells), 'touch' (a finger's event)
  // needs one that's drawn: DevTools holds it until the page's next frame has been put up, then hands it to the page
  op(kind, start) {
    if (this.error) return Promise.reject(this.error);
    const w = { op: kind, since: Date.now() };
    const p = start();
    w.done = p.then(() => {}, () => {}).then(() => { this.waiting.delete(w); this.version++; });
    this.waiting.add(w); this.version++; this.kick();
    return this.guard(p.finally(() => this.inFrame));      // (an answer given during a frame is handed over at its end: now() is right then)
  }
  // (a page that crashed never answers: the frame's error is what the caller sees)
  guard(p) { return this.error ? Promise.reject(this.error) : Promise.race([p, new Promise((_, reject) => { (this.onfail = this.onfail || new Set()).add(reject); p.then(() => this.onfail.delete(reject), () => this.onfail.delete(reject)); })]); }
  fail(e) {
    this.error = e; this.running = false;
    for (const w of this.waiting) if (w.reject) w.reject(e);
    for (const r of this.onfail || []) r(e);
    this.waiting.clear();
  }
  frames(n) { let last = Promise.resolve(); const go = async () => { for (let k = 0; k < n; k++) await this.wait(0.001); }; last = go(); return last; }

  // ---- the clock
  // The first frame is 1000 s after the document's own time origin, whenever it loaded: ahead of the real clock (Blink's
  // animation clock never goes back, and follows the real one while a frame's time is behind it), and the same number in
  // every run. Chrome shows a document its time in whole 0.1 ms, rounding what's between by a secret of the process: so
  // every frame comes at a whole 0.1 ms of it, 16.7, 16.6, 16.7 ms apart.
  // The animations start off that grid, by phase us (16; PHASE=, or {phase} for a page). On a screen the compositor starts them,
  // at a time of its own to the microsecond, so every load has another phase; here they would start on a frame, and a time in
  // seconds had 4 decimals, which a register (1/64 px) keeps exactly. With more it can read back a hair later than now, at some
  // phases every time (4, 16, 36, 48, 60, 72, 80, 92 us: 2 or 3 us late; at 0, 8, 20, 32 never): what css-fps's lost first
  // press was, and css-physics's double steps in a page's first second.
  async start() {
    await this.cdp.send('Performance.enable');
    const at = (await this.cdp.send('Performance.getMetrics')).metrics.find(m => m.name === 'NavigationStart').value * 1000;
    if (!(at > 0)) throw new Error('pump: no NavigationStart');
    if (mono() - at > 9e5) throw new Error('pump: the page took over 15 min to load');
    await this.cdp.send('Performance.disable');
    this.base = at + FIRST; this.n = 0; this.t = 0; this.shifted = 0; this.real0 = Date.now(); this.version++; this.kick();
  }
  stop() { this.base = null; }
  kick() { if (!this.running && this.base !== null && !this.error) { this.running = true; this.loop().catch(e => this.fail(e)); } }
  step() { return this.fps === 'uneven' ? UNEVEN[this.n % UNEVEN.length] * 1000 / 60 : 1000 / this.fps; }
  async frame(params = {}) {
    const dt = this.step(), next = this.t + (this.n ? dt : 0);
    // (a page that fell behind doesn't catch up: its time would run ahead of the timers started meanwhile)
    if (this.paced) { const ahead = next - (Date.now() - this.real0); if (ahead > 1) await sleep(ahead); else if (ahead < 0) this.real0 -= ahead; }
    let timer, over; this.inFrame = new Promise(r => { over = r; });
    // (a touch: its first frame is drawn, and every third after it if it's still waiting)
    const touches = this.ops('touch'), draw = this.drawNext || touches.some(w => (w.frames || 0) % 3 === 0); this.drawNext = false;
    for (const w of touches) w.frames = (w.frames || 0) + 1;
    // (+ 0.4 us: Chrome cuts it to whole microseconds)
    const r = await Promise.race([
      this.cdp.send('HeadlessExperimental.beginFrame', { frameTimeTicks: this.base + Math.round(next * 10) / 10 + 0.0004, interval: dt, noDisplayUpdates: !params.screenshot && !draw, ...params }),
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(`pump: frame ${this.n + 1} took more than 60 s (a page that crashed?)`)), 60000); })]).finally(() => clearTimeout(timer));
    // (once the page's animations run: at its first frame, or a few later while it still loads)
    if (this.n < 10 && this.phase && !this.shifted) this.shifted = (await this.cdp.send('Runtime.evaluate', { returnByValue: true, expression: `(d => { let n = 0;
      for (const a of document.getAnimations()) if (a.timeline === document.timeline && a.startTime !== null) { a.startTime -= d; n++; } return n; })(${this.phase / 1000})` })).result.value;
    // (on its way from there to the page: browser, compositor, main thread)
    if (draw) for (let k = 0; k < 3; k++) await this.cdp.send('Runtime.evaluate', { expression: '0' });
    this.n++; this.t = next; this.inFrame = null; over();
    return r;
  }
  ops(kind) { return [...this.waiting].filter(w => w.op && (!kind || w.op === kind)); }
  // everything that needs no frame ends, and what follows from it starts, until nothing moves any more
  async settle() {
    for (;;) {
      const v = this.version;
      await immediate();
      const now = this.ops('now');
      if (now.length) {      // (3 s and still going: it wants a frame after all)
        let timer; await Promise.race([...now.map(w => w.done), new Promise(r => { timer = setTimeout(r, 3000); })]).finally(() => clearTimeout(timer));
        for (const w of now) if (Date.now() - w.since > 3000) w.op = 'either';
      } else if (this.ops().length) await this.cdp.send('Runtime.evaluate', { expression: '0' });      // (answered after everything sent before it)
      await immediate();
      if (v === this.version) return;
    }
  }
  async loop() {
    while (this.base !== null) {
      await this.settle();
      if (!this.waiting.size || this.base === null) break;
      do {
        await this.frame();
        for (const w of [...this.waiting]) if (w.due !== undefined && w.due <= this.t + 0.01) { this.waiting.delete(w); this.version++; w.resolve(); }
      } while (!this.ops().length && this.waiting.size && Math.min(...[...this.waiting].map(w => w.due)) > this.t + 0.01 && !this.moved());
    }
    this.running = false;
    if (this.waiting.size) this.kick();      // (something came while the loop was ending)
  }
  // did anything start or end since the last look? (a timer that came due: its flow goes on now)
  moved() { const m = this.seen !== this.version; this.seen = this.version; return m; }
}

// ---- Playwright's page, on that clock -----------------------------------------------------------------------------------
const INPUT = {      // how CDP's input commands end (Chrome holds a move, a wheel notch and a finger's move for the next frame)
  'Input.dispatchMouseEvent': q => (q.type === 'mouseMoved' ? 'frame' : 'now'),
  'Input.dispatchTouchEvent': () => 'touch',
  'Input.dispatchKeyEvent': () => 'now', 'Input.insertText': () => 'now',
};
const wrapSession = (s, pump) => { const send = s.send.bind(s); s.send = (m, q = {}) => pump.op(INPUT[m] ? INPUT[m](q) : 'either', () => send(m, q)); return s; };
// a locator: what it returns is awaited on the page's clock
const wrapLocator = (l, pump) => new Proxy(l, { get(o, k) {
  const v = o[k]; if (typeof v !== 'function') return v;
  return (...a) => { let r; const run = () => (r = v.apply(o, a)); const out = run();
    if (out && typeof out.then === 'function') return pump.op(k === 'tap' ? 'touch' : 'either', () => out);
    return out && typeof out.boundingBox === 'function' ? wrapLocator(out, pump) : out; };
} });

async function clockPage(p, cdp, opts) {
  const pump = new Pump(cdp, opts), own = {};
  p.pump = pump; p.now = () => pump.t;
  p.waitForTimeout = ms => pump.wait(ms);
  for (const k of ['goto', 'reload', 'evaluate', '$eval', '$$eval', 'click', 'dblclick', 'hover', 'tap', 'focus', 'fill', 'press', 'check', 'uncheck', 'selectOption', 'waitForFunction',
    'waitForSelector', 'waitForLoadState', '$', '$$', 'title', 'content', 'textContent', 'getAttribute', 'isVisible', 'isChecked', 'addStyleTag', 'addScriptTag', 'setViewportSize', 'dispatchEvent', 'screenshot', 'locator']) own[k] = p[k].bind(p);
  for (const k of Object.keys(own)) if (!['goto', 'reload', 'evaluate', '$eval', 'screenshot', 'locator'].includes(k)) p[k] = (...a) => pump.op(k === 'tap' ? 'touch' : 'either', () => own[k](...a));
  p.locator = (...a) => wrapLocator(own.locator(...a), pump);
  // (the first frame of a new size is drawn: a later drawn one, for a touch, never ends otherwise)
  const resize = p.setViewportSize; p.setViewportSize = async o => { await resize(o); pump.drawNext = true; await pump.frames(1); };

  // loading takes no frames: the page is there whole at its first one, every time (Chrome draws while it loads; a page that
  // arrives in parts: {frames: true} runs the clock from the first bytes on)
  const load = go => async (...a) => {
    const o = a[a.length - 1] && typeof a[a.length - 1] === 'object' ? a[a.length - 1] : {}, { frames, ...rest } = o;
    if (a[a.length - 1] === o) a[a.length - 1] = rest;
    pump.stop(); while (pump.running) await sleep(1);
    if (!frames) { const r = await go(...a); await begin(); return r; }
    if (a[a.length - 1] === rest) a[a.length - 1] = { ...rest, waitUntil: 'commit' }; else a.push({ waitUntil: 'commit' });
    const r = await go(...a); await begin(); return r;
  };
  // (the pointer starts in the middle: at (0, 0), where Chrome otherwise has it, a timer of its own hovers what is there,
  // a frame earlier or later. opts.pointer: another place, or null)
  const begin = async () => {
    const v = p.viewportSize() || { width: 800, height: 600 }, at = opts.pointer === undefined ? [v.width / 2, v.height / 2] : opts.pointer;
    await pump.start();
    if (at && !opts.hasTouch) pump.op('frame', () => cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: at[0], y: at[1] })).catch(() => {});
    await pump.frames(1);      // (before it the document's clock reads 0, after it 1000 s)
  };
  p.goto = load(own.goto); p.reload = load(own.reload);

  // one message there and one back, so the clock knows at once whether the answer waits for frames
  const evaluate = async (fn, arg) => {
    if (!plain(arg) || (typeof fn !== 'function' && typeof fn !== 'string')) return pump.op('either', () => own.evaluate(fn, arg));
    const call = typeof fn === 'function' ? `(${fn})(${arg === undefined ? '' : JSON.stringify(arg, (k, x) => (typeof x === 'number' && !Number.isFinite(x) ? String(x) : x))})` : `(${fn}\n)`;
    const r = await pump.op('either', () => cdp.send('Runtime.evaluate', { expression: `(async()=>${PACK}(await ${call}))()`, awaitPromise: true, returnByValue: true, userGesture: true }));
    if (r.exceptionDetails) { const d = r.exceptionDetails; throw new Error('page.evaluate: ' + ((d.exception && (d.exception.description || d.exception.value)) || d.text)); }
    return unpack(r.result.value);
  };
  p.evaluate = evaluate;
  p.$eval = (sel, fn, arg) => (!plain(arg) || /^(text|xpath|css|id|role)=|^\/\/|>>|:(has-text|text|visible)/.test(sel) ? pump.op('either', () => own.$eval(sel, fn, arg))
    : evaluate(`((s,a)=>{const e=document.querySelector(s);if(!e)throw new Error('$eval: nothing matches '+s);return (${fn})(e,a)})(${JSON.stringify(sel)},${arg === undefined ? 'undefined' : JSON.stringify(arg)})`));
  // (the picture is a frame's own: one frame passes. No clip: crop it afterwards)
  p.screenshot = async (o = {}) => {
    const { path, type = 'png', quality, clip } = o; if (clip) throw new Error('pump: no clip in a screenshot, take the whole page');
    await pump.settle(); while (pump.running) await pump.inFrame, await immediate();
    pump.running = true; let r; try { r = await pump.frame({ screenshot: { format: type, ...(quality && { quality }) } }); } finally { pump.running = false; pump.kick(); }
    const buf = Buffer.from(r.screenshotData || '', 'base64'); if (path) require('fs').writeFileSync(path, buf); return buf;
  };

  const m = p.mouse, k = p.keyboard, mo = { move: m.move.bind(m), down: m.down.bind(m), up: m.up.bind(m), wheel: m.wheel.bind(m) }, ko = { down: k.down.bind(k), up: k.up.bind(k), type: k.type.bind(k), insertText: k.insertText.bind(k) };
  m.move = (...a) => pump.op('frame', () => mo.move(...a));
  let at = null; const moveTo = m.move; m.move = async (x, y, o) => { at = [x, y]; await moveTo(x, y, o); };
  m.wheel = (dx, dy) => evaluate(([x, y, dx, dy]) => {
    const goes = (e, k, d) => d && (k === 'y' ? e.scrollHeight > e.clientHeight + 1 && (d > 0 ? e.scrollTop + e.clientHeight < e.scrollHeight - 1 : e.scrollTop > 0) : e.scrollWidth > e.clientWidth + 1 && (d > 0 ? e.scrollLeft + e.clientWidth < e.scrollWidth - 1 : e.scrollLeft > 0));
    const root = document.scrollingElement;
    for (let e = document.elementFromPoint(x, y); e; e = e.parentElement) { const s = getComputedStyle(e), ok = v => e === root ? v !== 'hidden' : /auto|scroll/.test(v);
      if ((ok(s.overflowY) && goes(e, 'y', dy)) || (ok(s.overflowX) && goes(e, 'x', dx))) return e.scrollBy({ left: dx, top: dy, behavior: 'instant' }); }
  }, [...(at || (p.viewportSize() ? [p.viewportSize().width / 2, p.viewportSize().height / 2] : [0, 0])), dx, dy]);
  m.down = (...a) => pump.op('now', () => mo.down(...a)); m.up = (...a) => pump.op('now', () => mo.up(...a));
  m.click = async (x, y, { delay = 0, ...o } = {}) => { await m.move(x, y); await m.down(o); if (delay) await pump.wait(delay); await m.up(o); };
  k.down = (...a) => pump.op('now', () => ko.down(...a)); k.up = (...a) => pump.op('now', () => ko.up(...a)); k.insertText = (...a) => pump.op('now', () => ko.insertText(...a));
  k.type = (...a) => pump.op('now', () => ko.type(...a));
  k.press = async (key, { delay = 0 } = {}) => { const ks = key.length > 1 && key.includes('+') ? key.split(/\+(?!$)/) : [key]; for (const x of ks) await k.down(x); if (delay) await pump.wait(delay); for (const x of ks.reverse()) await k.up(x); };
  const c = p.context(), session = c.newCDPSession.bind(c);
  c.newCDPSession = async q => { const s = await session(q); return q.pump ? wrapSession(s, q.pump) : s; };
  return p;
}

// A browser whose pages are all on their own clocks. Behind it, a browser per page: Chrome takes frames for one page at a
// time (a second page's stop both, or crash the GPU process). A page that closes frees its browser for the next one.
// Low priority (nice 5): it can wait, the real-time checks other sessions run beside it can't
async function launch(opts = {}) {
  const free = [], all = new Set();
  const start = async () => {
    const was = os.getPriority(); let b;
    try { os.setPriority(Math.max(was, +(process.env['PUMP_NICE'] || 5))); b = await B.launch(opts); } finally { try { os.setPriority(was); } catch (e) {} }      // (raising it back needs a right: without it the harness stays low too)
    const one = { b, bs: await b.newBrowserCDPSession() }; all.add(one); return one;
  };
  free.push(await start());
  const newContext = async (o = {}) => {
    const { fps = process.env.FPS === 'uneven' ? 'uneven' : +(process.env.FPS || 60), paced, pointer, phase = +(process.env.PHASE || 16), ...rest } = o;
    let one = free.pop(); while (one && !one.b.isConnected()) { all.delete(one); one = free.pop(); }
    one = one || await start();
    const c = await one.b.newContext(rest), id = (await one.bs.send('Target.getBrowserContexts')).browserContextIds.at(-1), close = c.close.bind(c); let page = null, over = false;
    await c.addInitScript(() => { const t = document.timeline; performance.now = () => (t && t.currentTime) || 0; });
    c.newPage = async () => {
      if (page) throw new Error('pump: one page to a context (another context has a browser of its own)');
      const { width, height } = rest.viewport || { width: 1280, height: 720 }, got = c.waitForEvent('page'); page = true;
      await one.bs.send('Target.createTarget', { url: 'about:blank', width, height, enableBeginFrameControl: true, browserContextId: id });
      const p = page = await got; return clockPage(p, await c.newCDPSession(p), { fps, paced, pointer, phase, hasTouch: rest.hasTouch });
    };
    c.close = async (...a) => { if (over) return; over = true; const u = page && page.pump; if (u) { u.stop(); while (u.running) await sleep(1); } await close(...a).catch(() => {}); if (one.b.isConnected()) free.push(one); };
    return c;
  };
  return {
    newContext,
    newPage: async o => { const c = await newContext(o), p = await c.newPage(); p.close = () => c.close(); return p; },
    isConnected: () => [...all].some(x => x.b.isConnected()),
    version: () => [...all][0].b.version(),
    close: async () => { await Promise.all([...all].map(x => x.b.close().catch(() => {}))); all.clear(); free.length = 0; },
  };
}

// run jobs() of a list at once, JOBS (default half the threads, 8 at most) at a time
// (read past runid.js, which looks for process.env.X: how many run at once is no other check)
const JOBS = () => +(process.env['JOBS'] || Math.max(1, Math.min(8, Math.floor(os.availableParallelism() / 2))));
async function pool(items, fn, n = JOBS()) {
  const out = []; let next = 0;
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => { while (next < items.length) { const k = next++; out[k] = await fn(items[k], k); } }));
  return out;
}

module.exports = { available, launch, pool, JOBS, args: B.args, UNEVEN };
