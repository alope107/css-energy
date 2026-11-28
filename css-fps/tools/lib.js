// lib.js: harness helpers for riftlab pages (harness only: the pages never run script)
const B = require('../../shared/js/browser.js').profile('physics');
const KEYS = {ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39};

async function open(page, opts = {}) {
  const b = await B.launch();
  const p = await B.open(b, page, {viewport: opts.viewport || {width: 960, height: 540}});
  const info = await p.evaluate(() => { const m = document.documentElement.outerHTML.match(/<!--BODYINFO (.*?)-->/); return m && JSON.parse(m[1]); });
  const cdp = await p.context().newCDPSession(p);
  return {b, p, cdp, info};
}

// the engine's state from #LS: registers by name
async function state(p, names) {
  return p.evaluate(ns => {
    const s = getComputedStyle(document.getElementById('LS'));
    return Object.fromEntries(ns.map(n => [n, parseFloat(s.getPropertyValue('--' + n))]));
  }, names);
}

// hold a key for ms as a keyboard does: one keydown, the OS's repeat delay (opts.delay, default 500 ms; 0: repeats from
// the start), then autorepeats at 30 Hz, then keyup. ' ' is Space.
const KEYS2 = Object.assign({' ': 32}, KEYS);
async function hold(t, key, ms, opts = {}) {
  const delay = opts.delay === undefined ? 500 : opts.delay;
  const code = key === ' ' ? 'Space' : key;
  const send = (type, rep) => t.cdp.send('Input.dispatchKeyEvent', {type, key, code, windowsVirtualKeyCode: KEYS2[key], autoRepeat: !!rep});
  await send('rawKeyDown');
  const t0 = Date.now();
  if (delay) await t.p.waitForTimeout(Math.min(delay, ms));
  while (Date.now() - t0 < ms) { await send('rawKeyDown', true); await t.p.waitForTimeout(33); }
  await send('keyUp');
}

// record the player every frame from inside the page (rAF; harness only): [ms, X0, Z0, YO]
async function startLog(p) {
  await p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const log = window.__log = []; const t0 = performance.now();
    const f = () => { if (window.__log !== log) return; log.push([Math.round(performance.now() - t0), ...['X0', 'Z0', 'YO'].map(n => parseFloat(s.getPropertyValue('--' + n)))]); requestAnimationFrame(f); };
    requestAnimationFrame(f); });
}
async function stopLog(p) { return p.evaluate(() => { const l = window.__log; window.__log = null; return l; }); }

// world point -> page px, through the camera (gen.py: translateZ(P) rotateX(PITCH) rotateY(yt) translate(-eye))
async function project(t, pt) {
  const c = t.info.consts;
  const st = await state(t.p, ['X0', 'Y0', 'Z0', 'yt']);
  const e = [st.X0, st.Y0 - c.EYE, st.Z0], r = pt.map((v, k) => v - e[k]);
  const cy = Math.cos(st.yt), sy = Math.sin(st.yt), ph = c.PITCH * Math.PI / 180, cp = Math.cos(ph), sp = Math.sin(ph);
  const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy;
  const y2 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
  const P = +c.PERSP, sx = x1 * P / -z2, sy2 = y2 * P / -z2;
  const box = await t.p.evaluate(() => { const r = document.querySelector('.arena').getBoundingClientRect(); return [r.left, r.top, r.width]; });
  const u = box[2] / c.VW;
  return [box[0] + (c.VW / 2 + sx) * u, box[1] + (c.VH / 2 + sy2) * u, z2 < 0];
}

// a press of about ms at page px (x, y): moves there first so the hover cell (the aim) is up to date
async function click(t, x, y, ms = 120) {
  await t.p.mouse.move(x, y);
  await t.p.waitForTimeout(80);
  await t.p.mouse.down();
  await t.p.waitForTimeout(ms);
  await t.p.mouse.up();
  await t.p.waitForTimeout(60);
}

// press a page element (a weapon slot, reset) by selector
async function press(t, sel, ms = 120) {
  const r = await t.p.evaluate(s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }, sel);
  await click(t, r[0], r[1], ms);
}

module.exports = {open, state, hold, startLog, stopLog, project, click, press};
