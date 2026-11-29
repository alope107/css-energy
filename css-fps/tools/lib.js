// lib.js: harness helpers for riftlab pages (harness only: the pages never run script)
const B = require('../../shared/js/browser.js').profile('physics');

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
  const send = (type, rep) => t.cdp.send('Input.dispatchKeyEvent', Object.assign({}, e, {type: type === 'up' ? 'keyUp' : e.text ? 'keyDown' : 'rawKeyDown', autoRepeat: !!rep},
                                                                       type === 'up' ? {text: undefined} : {}));
  await send('down');
  const t0 = Date.now();
  if (delay) await t.p.waitForTimeout(Math.min(delay, ms));
  while (Date.now() - t0 < ms && !(opts.ctl && opts.ctl.stop)) { await send('down', true); await t.p.waitForTimeout(every); }
  await send('up');
}
// a tap: one keydown, held ms (a person's tap is ~80 ms: one sent with no gap falls between two frames), keyup
async function tap(t, key, ms = 80) { await hold(t, key, ms, {delay: ms}); }
// a jump: Space tapped, then pressed again 80 ms later (held ms: the walk goes on)
async function dtap(t, ms = 80, opts = {}) { await tap(t, ' '); await t.p.waitForTimeout(80); await hold(t, ' ', ms, Object.assign({delay: ms}, opts)); }
// one notch of the mouse wheel over the game (dy > 0: down, the next gun), with the pointer at the arena's centre
// (opts.stay: where it is, so the look doesn't move)
async function wheel(t, dy = 100, opts = {}) {
  if (!opts.stay) { const A = await arena(t); await t.p.mouse.move(A.cx, A.cy); }
  await t.p.mouse.wheel(0, dy); await t.p.waitForTimeout(350);
}

// record the player every frame from inside the page (rAF; harness only): [ms, X0, Z0, yt]
async function startLog(p) {
  await p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); const log = window.__log = []; const t0 = performance.now();
    const f = () => { if (window.__log !== log) return; log.push([Math.round(performance.now() - t0), ...['X0', 'Z0', 'yt'].map(n => parseFloat(s.getPropertyValue('--' + n)))]); requestAnimationFrame(f); };
    requestAnimationFrame(f); });
}
async function stopLog(p) { return p.evaluate(() => { const l = window.__log; window.__log = null; return l; }); }

// the arena's box and its scale (page px per view px)
async function arena(t) {
  const c = t.info.consts;
  const r = await t.p.evaluate(() => { const b = document.querySelector('.arena').getBoundingClientRect(); return [b.left, b.top, b.width]; });
  return {left: r[0], top: r[1], u: r[2] / c.VW, cx: r[0] + r[2] / 2, cy: r[1] + r[2] * c.VH / c.VW / 2};
}

// the look now: yaw (YT + YP + sx * LOOKX) and pitch (PITCH - sy * LOOKY), the pointer from .ptr
async function look(t) {
  const c = t.info.consts;
  const st = await state(t.p, ['X0', 'Y0', 'Z0', 'yt']);
  const pt = await t.p.evaluate(() => { const s = getComputedStyle(document.querySelector('.ptr')); return [parseFloat(s.getPropertyValue('--sx')), parseFloat(s.getPropertyValue('--sy'))]; });
  return {eye: [st.X0, st.Y0 - c.EYE, st.Z0], yt: st.yt, yaw: st.yt + pt[0] * c.LOOKX, pitch: c.PITCH * Math.PI / 180 - pt[1] * c.LOOKY};
}

// world point -> page px, through the camera as it is now (the look included): [x, y, in front]
async function project(t, pt) {
  const c = t.info.consts, L = await look(t), A = await arena(t);
  const r = pt.map((v, k) => v - L.eye[k]);
  const cy = Math.cos(L.yaw), sy = Math.sin(L.yaw), cp = Math.cos(L.pitch), sp = Math.sin(L.pitch);
  const x1 = r[0] * cy + r[2] * sy, z1 = -r[0] * sy + r[2] * cy;
  const y2 = r[1] * cp - z1 * sp, z2 = r[1] * sp + z1 * cp;
  const P = +c.PERSP;
  return [A.cx + x1 * P / -z2 * A.u, A.cy + y2 * P / -z2 * A.u, z2 < 0];
}

// the page px to put the mouse at so that the crosshair (the screen's centre) points at the world point pt; throws if
// that is past the edge band (where the view would keep turning)
async function aim(t, pt) {
  const c = t.info.consts, L = await look(t), A = await arena(t);
  const d = pt.map((v, k) => v - L.eye[k]);
  const yaw = Math.atan2(d[0], -d[2]), pitch = Math.asin(-d[1] / Math.hypot(...d));
  const dy = ((yaw - L.yt) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
  const sx = dy / c.LOOKX, sy = (c.PITCH * Math.PI / 180 - pitch) / c.LOOKY;
  if (Math.abs(sx) > c.EDGE - 5 || Math.abs(sy) > c.VH / 2 - 5) throw new Error(`can't aim at ${pt}: pointer (${sx.toFixed(0)}, ${sy.toFixed(0)})`);
  return [A.cx + sx * A.u, A.cy + sy * A.u];
}

// aim at pt even if it's behind: turn with the edge band (the pointer at the side it lies on) until aim() can reach it
async function face(t, pt) {
  for (let k = 0; k < 40; k++) {
    try { const a = await aim(t, pt); await t.p.mouse.move(a[0], a[1]); await t.p.waitForTimeout(200); return a; }
    catch (e) {
      const c = t.info.consts, L = await look(t), A = await arena(t);
      const d = pt.map((v, i) => v - L.eye[i]), yaw = Math.atan2(d[0], -d[2]);
      const dy = ((yaw - L.yt) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
      await t.p.mouse.move(A.cx + Math.sign(dy) * (c.VW / 2 - 8) * A.u, A.cy); await t.p.waitForTimeout(150);
    }
  }
  throw new Error(`couldn't face ${pt}`);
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

module.exports = {open, state, hold, tap, dtap, wheel, startLog, stopLog, arena, look, project, aim, face, click, press};
