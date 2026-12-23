#!/usr/bin/env node
// lab.js — a browser that has the device lab's page open (labserver.js, `make lab`: a phone, a Mac's Safari, a desktop Chrome on
// a real GPU), behind the part of Playwright's Browser/Page API the evaluate-based tools use, as safari.js is for safaridriver.
//
//   BROWSER=lab node tools/smoke.js out/p16.html       (css-physics; css-fps's tools/lib.js too)
// runs the tool on every device connected, one after the other (LAB_AT_ONCE=1: at once; a tool that writes a page to open it, as
// xcheck.js does, would then overwrite its other run's), and ends with a line per device: PASS or FAIL, its name, its last line.
//   LAB_DEVICE=2 | iphone     only that one: its number, or a part of its name
//   LAB_VIEW=device           the page as large as the device's window, whatever size the tool asks for (what a user of it sees)
//   LAB_SCRIPT_MS (120000)    how long one evaluate may take
//
//   node shared/js/lab.js                              the devices: name, screen, frame rate, graphics, user agent
//   node shared/js/lab.js fps PAGE [ms]                each one's frame times on a built page
//   node shared/js/lab.js eval PAGE 'expression'       … what it says there
//   node shared/js/lab.js speed PAGE                   how much slower each one restyles the page than headless Chromium here: the
//                                                      SLOW= that makes css-fps's tools as slow as that phone
//   node shared/js/lab.js ask PAGE 'what to do' [s]    the person at the device is shown the words; their touches and the page's
//                                                      frames, recorded for s seconds from the first one on (OUT=file.json keeps them)
//
//   const L = require('../../shared/js/lab.js');
//   const b = await L.launch();      // in a tool: as above (it runs again, once per device; {fingers: true}: per phone). launch({device: 2}): that one, here
//   const p = await b.newPage({viewport: {width: 1000, height: 900}});  await p.goto('out/p16.html');  await p.evaluate(() => innerWidth);
//   const r = await p.ask('Drag a box with one finger', {seconds: 6});      // r.log, r.s: shared/android/page.js's formats and verdicts
//
// What a page can't do from inside itself is refused, in so many words: real input (CSS ignores a script's: no :active, no :hover, no
// touch), screenshots, CDP. `p.trusted` is false here, for a tool that can do without. One page at a time per device, one tool at a time:
// a second one waits for the first.
const http = require('http'), fs = require('fs'), path = require('path'), url = require('url');
const FILE = () => process.env.LAB_FILE || path.join(require('os').tmpdir(), 'css-energy-lab.json');      // (labserver.js writes it)
const SCRIPT_MS = +process.env.LAB_SCRIPT_MS || 120000;
const START = 'run `make lab` at the repo root and open the URL it prints on the device (shared/README.md#device-lab)';
const NOCDP = "there's no DevTools connection to the device: no traces, no throttling, no screencast, no synthetic input";
const INPUT = "a page can't make real input: CSS ignores a script's events (no :active, no :hover, no touch). Run this in Chromium, or BROWSER=safari; or ask the person at the device: page.ask(…)";

// the running server: its state file names it, and holds the key commands need
function state() {
  let s = {}; try { s = JSON.parse(fs.readFileSync(FILE(), 'utf8')); } catch (e) {}
  if (!s.url) throw new Error(`lab: no device lab is running: ${START}`);
  return s;
}
const agent = new http.Agent({ keepAlive: true });
// one request; the answer's text, or with onLine its lines as they come (then the request, to end it)
function call(p, body, onLine) {
  const s = state(), data = body === undefined ? undefined : JSON.stringify(body, enc), u = new URL(p, s.url);
  return new Promise((ok, no) => {
    const q = http.request(u, { method: data ? 'POST' : 'GET', agent: onLine ? undefined : agent, headers: { 'x-lab-key': s.key, ...(data ? { 'Content-Length': Buffer.byteLength(data) } : {}) } }, r => {
      let t = ''; r.setEncoding('utf8');
      const lines = onLine && r.statusCode === 200; if (lines) ok(q);
      r.on('data', c => { t += c; if (lines) for (let i; (i = t.indexOf('\n')) >= 0; t = t.slice(i + 1)) onLine(JSON.parse(t.slice(0, i))); });
      r.on('end', () => { if (lines) onLine({ ev: 'end' }); else if (r.statusCode === 200) ok(t); else no(new Error(`lab: ${u.pathname}: ${r.statusCode} ${t.slice(0, 200)}`)); });
      r.on('error', () => { if (lines) onLine({ ev: 'end' }); });
    });
    q.on('error', e => no(new Error(e.code === 'ECONNREFUSED' ? `lab: the device lab isn't running any more: ${START}` : `lab: ${e.message}`)));
    if (data) q.write(data); q.end();
  });
}
// what JSON has no word for (labdevice.js has the same two)
const enc = function (k, v) { return typeof v === 'number' && (!Number.isFinite(v) || Object.is(v, -0)) ? { $lab: Object.is(v, -0) ? '-0' : String(v) } : v === undefined && Array.isArray(this) ? { $lab: 'undefined' } : v; };
const dec = (k, v) => v && typeof v === 'object' && typeof v.$lab === 'string' ? (v.$lab === 'undefined' ? undefined : +v.$lab) : v;

// the devices here now (and what the tool may use of them: LAB_DEVICE)
async function devices(which = process.env.LAB_DEVICE) {
  const t0 = Date.now(); let all, here, got, said = false;
  // (a browser that was killed, or a phone just put to sleep, is on the server's list until it has missed it for 30 s: a tool that took
  // it would wait that long and fail. So: only who has been heard from since now)
  for (let ask = '?wake'; ; ask = '') {
    all = JSON.parse(await call('/ctl/devices' + ask)); here = all.devices.filter(d => !d.gone);
    got = !which ? here : here.filter(d => /^\d+$/.test(which) ? d.id === +which : d.name.toLowerCase().includes(which.toLowerCase()));
    const quiet = got.filter(d => all.now - d.heard < t0); if (!quiet.length) break;
    if (!said && Date.now() - t0 > 2000) { said = true; console.error(`lab: waiting for a sign of life from ${quiet.map(d => d.name).join(', ')}`); }
    await new Promise(r => setTimeout(r, 30));
  }
  if (!got.length) throw new Error(which && here.length ? `lab: no device "${which}" here: ${here.map(d => `${d.id} ${d.name}`).join(', ')}` : `lab: no device is connected: open ${all.url} on one (shared/README.md#device-lab)`);
  return got;
}

// a file (or its file:// URL) under the main checkout -> its place there, which the server knows it by
const rel = f => { const p = path.relative(state().root, f.startsWith('file:') ? url.fileURLToPath(f) : fs.existsSync(f) ? fs.realpathSync(f) : path.resolve(f)).split(path.sep).join('/');
  if (/^[a-z]+:\/\//i.test(f) && !f.startsWith('file:')) throw new Error(`lab: ${f}: the lab opens built pages of this repo only`); return p; };
const fileUrl = f => url.pathToFileURL(path.resolve(f)).href;

// anything of a Playwright object this one hasn't: refused when it's called, with the reason
const REAL = /^(mouse|keyboard|touchscreen|click|dblclick|tap|hover|press|type|fill|check|uncheck|focus|selectOption|dragAndDrop|dragTo|setInputFiles)$/;
const refuse = (what, why) => new Proxy(async () => { throw new Error(`lab: ${what}: ${why}`); }, { get: (f, k) => k === 'then' || typeof k === 'symbol' ? undefined : refuse(`${what}.${k}`, why) });
const only = (o, what) => new Proxy(o, { get: (o, k) => k in o || typeof k === 'symbol' || k === 'then' ? o[k]
  : refuse(`${what}.${k}`, REAL.test(k) ? INPUT : /screenshot|video|pdf/.test(k) ? "a page can't take a picture of itself; BROWSER=safari can, and the person at the device" : /CDP/.test(k) ? NOCDP : "not something the device lab has; it runs what page.evaluate() can do") });

function page(l, opts, closed) {
  const asked = process.env.LAB_VIEW === 'device' ? null : opts.viewport; let view = asked || {}, at = 'about:blank';
  const run = async (cmd, timeout = SCRIPT_MS) => {
    const r = JSON.parse(await call('/ctl/run', { lease: l.lease, cmd, timeout }), dec);
    if (!r.error) return r.ok;
    const e = new Error(`${cmd.op === 'eval' ? 'page.evaluate: ' : 'lab: '}${r.error.name && r.error.name !== 'Error' ? r.error.name + ': ' : ''}${r.error.message}`);
    if (r.error.stack) e.stack = `${e.message}\n    in the page: ${r.error.stack.split('\n').slice(0, 4).join('\n    ')}\n${e.stack.split('\n').slice(1).join('\n')}`; throw e;
  };
  const evaluate = (fn, arg) => run({ op: 'eval', src: String(fn), fn: typeof fn === 'function', args: JSON.stringify([arg], enc) });
  const on = (sel, src, arg, all) => evaluate(([sel, src, arg, all]) => { const e = all ? [...document.querySelectorAll(sel)] : document.querySelector(sel); if (!e) throw new Error(`no element ${sel}`); return (0, eval)(`(${src})`)(e, arg); }, [sel, String(src), arg, all]);
  const P = {
    trusted: false, device: l.device,
    async goto(f) { const r = await run({ op: 'goto', path: rel(f), ...view }, Math.max(SCRIPT_MS, 90000)); at = f; P.view = r; for (const why of r.said) console.error(`lab: ${l.device.name}: loading ${path.basename(f)} ${why}; loaded again`); return null; },
    evaluate, $eval: (sel, f, arg) => on(sel, f, arg), $$eval: (sel, f, arg) => on(sel, f, arg, true),
    waitForTimeout: ms => new Promise(r => setTimeout(r, ms)),
    async waitForFunction(fn, arg, { timeout = 30000 } = {}) { const t0 = Date.now(); for (;;) { const v = await evaluate(fn, arg); if (v) return { jsonValue: async () => v }; if (Date.now() - t0 > timeout) throw new Error(`lab: waitForFunction: nothing in ${timeout} ms`); await P.waitForTimeout(50); } },
    addStyleTag: ({ content }) => evaluate(c => { const s = document.createElement('style'); s.textContent = c; document.head.append(s); }, content),
    locator: sel => only({ boundingBox: () => evaluate(s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: r.height }; }, sel),
      count: () => evaluate(s => document.querySelectorAll(s).length, sel) }, `locator('${sel}')`),
    async setViewportSize(v) { if (asked !== null) { view = v; P.view = { ...P.view, ...await run({ op: 'size', ...v }) }; } },
    viewportSize: () => P.view ? { width: P.view.width, height: P.view.height } : asked || null,
    content: () => evaluate(() => document.documentElement.outerHTML), title: () => evaluate(() => document.title), url: () => at,
    // the person at the device does something real: labdevice.js has what comes back. read (and its arg): a function for the page that returns the
    // function to read it with on every frame
    ask(say, { seconds = 8, wait = 120, read, arg } = {}) { console.error(`lab: ${l.device.name}: asking for "${say}" (Start within ${wait} s)`); return run({ op: 'ask', say, seconds, wait, read: read && String(read), args: JSON.stringify([arg], enc) }, (2 * wait + seconds + 30) * 1000); },
    async close() { if (closed()) await run({ op: 'blank' }).catch(() => {}); },
    // (a CDP session may be opened, by a tool that opens one in any case; what it's asked is refused)
    context: () => only({ close: () => P.close(), pages: () => [P], newCDPSession: async () => refuse('CDP', NOCDP) }, 'page.context()'),
  };
  return only(P, 'page');
}

// a device to this tool alone, until close() or the process ends
async function lease(device) {
  const who = [path.basename(process.argv[1] || 'node'), ...process.argv.slice(2).map(a => path.basename(a))].join(' ').slice(0, 120); let done;
  const l = { device, over: false }, granted = new Promise((ok, no) => { done = { ok, no }; });
  const q = await call('/ctl/lease', { device: device.id, who }, m => {
    if (m.ev === 'granted') { l.lease = m.lease; done.ok(); } else if (m.ev === 'waiting') console.error(`lab: ${device.name} is in use (${m.for}): waiting for it`);
    else if (m.ev === 'end') { l.over = true; done.no(new Error('lab: the server stopped')); } else if (m.ev === 'hidden') console.error(`lab: ${device.name}: its tab is hidden, where browsers draw no frames: bring it to the front, screen on`);
    else if (m.ev === 'visible') console.error(`lab: ${device.name}: in front again`);
  });
  await granted; granted.catch(() => {}); q.socket.unref();      // (a tool that forgets close() still ends)
  l.end = () => { l.over = true; q.destroy(); };
  return l;
}

const RUN = process.env.LAB_RUN ? JSON.parse(process.env.LAB_RUN) : null;      // (set by everyDevice: the one device of this run)
// (killed, however hard, that run takes this one along: else it kept the device)
if (RUN && process.channel) { process.on('disconnect', () => process.exit(2)); process.channel.unref(); }
async function launch({ device, fingers } = {}) {
  if (device === undefined && !RUN) return everyDevice(fingers);
  const id = device === undefined ? RUN.id : device, l = await lease((await devices(String(id)))[0]); let open = false;
  const newPage = async (opts = {}) => { if (open) throw new Error('lab: one page at a time: close the other first'); open = true; return page(l, opts, () => open && !(open = false)); };
  return only({
    device: l.device, version: () => l.device.version, isConnected: () => !l.over, newPage,
    newContext: async (o = {}) => only({ newPage: p => newPage({ ...o, ...p }), close: async () => {}, pages: () => [] }, 'context'), contexts: () => [],
    async close() { l.end(); },
  }, 'browser');
}

// this tool again, once per device; its output as it is, then a line per device. Never returns: this run ends with it
async function everyDevice(fingers) {
  const { spawn } = require('child_process'), here = await devices(), all = fingers ? here.filter(d => d.coarse && d.fingers) : here, kids = new Set(), out = [];
  if (!all.length) throw new Error(`lab: none of the devices here has a touch screen (${here.map(d => d.name).join(', ')})`);
  process.on('exit', () => { for (const k of kids) k.kill(); });
  const one = d => new Promise(ok => {
    let last = '', buf = ''; const env = { ...process.env, LAB_RUN: JSON.stringify({ id: d.id, engine: d.engine, name: d.name }) };
    const k = spawn(process.execPath, [...process.execArgv, ...process.argv.slice(1)], { env, stdio: ['inherit', 'pipe', 'inherit', 'ipc'] }); kids.add(k);
    if (all.length > 1 && !process.env.LAB_AT_ONCE) console.log(`--- ${d.name}`);
    k.stdout.setEncoding('utf8');
    const line = s => { if (s.trim()) last = s; console.log(process.env.LAB_AT_ONCE && all.length > 1 ? `[${d.id}] ${s}` : s); };
    k.stdout.on('data', c => { buf += c; for (let i; (i = buf.indexOf('\n')) >= 0; buf = buf.slice(i + 1)) line(buf.slice(0, i)); });
    k.on('close', (code, sig) => { kids.delete(k); if (buf) line(buf); ok({ d, code: sig ? 2 : code, last }); });
  });
  if (process.env.LAB_AT_ONCE) out.push(...await Promise.all(all.map(one))); else for (const d of all) out.push(await one(d));
  const bad = out.filter(o => o.code), label = d => `${d.name}${all.filter(x => x.name === d.name).length > 1 ? ` (${d.id})` : ''}`;
  if (all.length > 1) { for (const o of out) console.log(`${o.code ? 'FAIL' : 'PASS'} ${label(o.d)}: ${o.last}`);
    console.log(bad.length ? `FAIL ${bad.length} of ${out.length}: ${bad.map(o => label(o.d)).join(', ')}` : `PASS ${out.length}/${out.length}`); }
  process.exit(Math.max(0, ...out.map(o => o.code)));
}
// the engine of the device this run is on (firefox, webkit or chromium), known before launch(): how many steps a frame it runs, what it lacks
const engine = () => RUN ? RUN.engine : 'chromium';

// ---- the command line
const stats = gaps => { const s = [...gaps].sort((a, b) => a - b), q = x => s[Math.min(s.length - 1, Math.floor(s.length * x))]; return { n: s.length, median: q(0.5), p95: q(0.95), max: s[s.length - 1], fps: 1000 * s.length / s.reduce((a, b) => a + b, 0) }; };
const frameTimes = (p, ms) => p.evaluate(ms => new Promise(ok => { const T = []; requestAnimationFrame(function f(t) { T.push(t); if (t - T[0] < ms) requestAnimationFrame(f); else ok(T.slice(1).map((t, i) => t - T[i])); }); }), ms);
// ms to restyle every element of the page (a custom property set on the root is inherited by all): what these pages' frames are made of. In
// batches of 30 ms or more, for clocks that tick once a ms; the fastest batch, for a busy machine
const restyle = p => p.evaluate(() => { const h = document.documentElement, b = document.body; let k = 1, best = Infinity, n = 0;
  const batch = () => { const t = performance.now(); for (let i = 0; i < k; i++) { h.style.setProperty('--lab-n', n++); b.offsetHeight; } return performance.now() - t; };
  while (batch() < 30) k *= 2; for (const t = performance.now(); performance.now() - t < 1500 || best === Infinity;) best = Math.min(best, batch() / k); h.style.removeProperty('--lab-n'); return best; });
// what a person's touches were: fingers, how often each was reported (a second), how late the page heard of them (ms); touches(): in words
function tally(r) {
  const down = new Set(); let most = 0; const T = {}, late = [];
  for (const [t, k, c, , ts] of r.log) for (const [id] of c) { if (/start|down/.test(k)) down.add(id); else if (/end|cancel|up/.test(k)) down.delete(id); most = Math.max(most, down.size); if (k === 'touchmove') (T[id] = T[id] || []).push(ts); if (/^touch/.test(k)) late.push(t - ts); }
  const n = k => r.log.filter(e => e[1] === k).length, gaps = Object.values(T).flatMap(a => a.slice(1).map((t, i) => t - a[i])).filter(g => g > 0 && g < 100).sort((a, b) => a - b); late.sort((a, b) => a - b);
  return { n, most, rate: gaps.length ? Math.round(1000 / gaps[gaps.length >> 1]) : 0, late: late.length ? [late[late.length >> 1], late[Math.floor(late.length * .95)]] : null };
}
function touches(r) {
  const { n, most, rate, late } = tally(r);
  return `${n('touchstart')} landings, up to ${most} at once, ${n('touchmove')} moves${rate ? ` (about ${rate} a second)` : ''}, ${n('touchend')} lifts, ${n('touchcancel')} cancelled${n('contextmenu') ? `, ${n('contextmenu')} long presses` : ''}${late ? `; heard ${late[0].toFixed(0)} ms after the touch (95%: ${late[1].toFixed(0)} ms)` : n('mousedown') ? `; a mouse: ${n('mousedown')} presses, ${n('mousemove')} moves` : ''}`;
}
async function main([cmd = 'devices', file, ...rest]) {
  if (cmd === 'devices') { for (const d of await devices()) console.log(`${d.id}  ${d.name}: ${d.screen}, window ${d.window}, ${d.hz} Hz, ${d.gpu}${d.visible ? '' : '; HIDDEN'}${d.by ? `; running ${d.by}` : ''}\n   ${d.ua}\n   ${d.version}, ${d.os}, ${d.cores} cores, ${d.fingers} fingers${d.coarse ? ' (coarse)' : ''}; if() ${d.ifs ? 'yes' : 'no'}, scroll timelines ${d.timelines ? 'yes' : 'no'}${d.secure ? '' : '; not a secure context'}`); return 0; }
  if (!['fps', 'speed', 'eval', 'ask'].includes(cmd) || !file || /eval|ask/.test(cmd) && !rest[0]) { console.error("usage: node shared/js/lab.js [devices | fps PAGE [ms] | speed PAGE | eval PAGE 'expression' | ask PAGE 'what to do' [seconds]]"); return 2; }
  let here = 0;
  // (the fastest of five launches: on this machine, busy, one read 22 to 48 ms for the same page)
  if (cmd === 'speed') { const B = require('./browser.js').profile('physics'), T = []; let v; for (let k = 0; k < 5; k++) { const b = await B.launch(); v = b.version(); T.push(await restyle(await B.open(b, file, { viewport: { width: 960, height: 540 } }))); await b.close(); }
    here = Math.min(...T); console.log(`headless Chromium ${v} here: ${here.toFixed(2)} ms to restyle the whole page (${T.map(t => t.toFixed(1)).join(' ')})`); }
  const one = async d => {
    const b = await launch({ device: d.id }); try { const p = await b.newPage({ viewport: null }); await p.goto(file); const v = p.view, where = `${d.name}, ${v.width}x${v.height} @${v.dpr}`;
      if (cmd === 'eval') return `${where}: ${JSON.stringify(await p.evaluate(rest[0]))}`;
      if (cmd === 'fps') { await p.waitForTimeout(1000); const s = stats(await frameTimes(p, +rest[0] || 5000)); return `${where}: ${s.fps.toFixed(1)} fps; frames ${s.median.toFixed(1)} ms (median), ${s.p95.toFixed(1)} (95%), ${s.max.toFixed(1)} (longest) of ${s.n}; ${d.gpu}`; }
      if (cmd === 'speed') { const ms = await restyle(p); return `${where}: ${ms.toFixed(2)} ms, ${(ms / here).toFixed(1)} times as long${d.engine === 'chromium' ? `: SLOW=${Math.max(1, ms / here).toFixed(1)}` : ' (another engine, not only another CPU)'}`; }
      const r = await p.ask(rest[0], { seconds: +rest[1] || 8 }), f = r.s.length > 2 ? stats(r.s.slice(1).map((x, i) => x[x.length - 1] - r.s[i][r.s[i].length - 1])) : null;
      if (process.env.OUT) fs.writeFileSync(process.env.OUT.replace(/(\.json)?$/, `${(await devices()).length > 1 ? '-' + d.id : ''}.json`), JSON.stringify({ device: d, page: file, say: rest[0], view: v, ...r }));
      return `${where}: ${touches(r)}; ${f ? `${f.fps.toFixed(1)} fps, 95% of frames within ${f.p95.toFixed(1)} ms` : 'no frames'}`;
    } finally { await b.close(); } };
  const got = await Promise.allSettled((await devices()).map(d => one(d).catch(e => { throw new Error(`${d.name}: ${e.message}`); })));
  for (const g of got) console.log(g.status === 'fulfilled' ? g.value : `FAIL ${g.reason.message}`);
  return got.some(g => g.status === 'rejected') ? 1 : 0;
}

module.exports = { launch, devices, engine, fileUrl, state, stats, frameTimes, restyle, tally, touches, enc, dec, INPUT };
if (require.main === module) main(process.argv.slice(2)).then(c => process.exit(c), e => { console.error(e.message); process.exit(1); });
