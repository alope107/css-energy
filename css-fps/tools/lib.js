// lib.js: harness helpers for riftlab pages (harness only: the pages never run script)
const B = require('../../shared/js/browser.js').profile('physics');

// every browser open() and openParts() launch, until closed: closeAll() closes what a failed check left open
const live = new Set();
const track = b => { live.add(b); const close = b.close.bind(b); b.close = async () => { live.delete(b); await close(); }; return b; };
async function closeAll() { for (const b of [...live]) await b.close().catch(() => {}); }

async function open(page, opts = {}) {
  const b = track(await B.launch());
  const p = await B.open(b, page, opts.page || {viewport: opts.viewport || {width: 960, height: 540}});
  const info = await p.evaluate(() => { const m = document.documentElement.outerHTML.match(/<!--BODYINFO (.*?)-->/); return m && JSON.parse(m[1]); });
  const cdp = await p.context().newCDPSession(p);
  return {b, p, cdp, info};
}

// open the page as a slow network or a loaded machine's parser delivers it: over HTTP in two parts, pause ms apart, split
// `slot` slots into the gun wheel's slots (the parser stops there). Returns open()'s handle, plus srv (closed with the
// browser).
async function openParts(page, slot, pause = 500, opts = {}) {
  const http = require('http'), fs = require('fs');
  const html = fs.readFileSync(page), s = html.indexOf('<i class="sl"></i>');
  if (s < 0) throw new Error('openParts: no gun wheel slots in ' + page);
  const at = s + '<i class="sl"></i>'.length * slot;
  const srv = http.createServer((q, r) => { r.writeHead(200, {'content-type': 'text/html; charset=utf-8'});
    r.write(html.subarray(0, at)); setTimeout(() => r.end(html.subarray(at)), pause); }).listen(0, '127.0.0.1');
  await new Promise(r => srv.on('listening', r));
  const b = track(await B.launch());
  const p = await b.newPage(opts.page || {viewport: opts.viewport || {width: 960, height: 540}});
  await p.goto(`http://127.0.0.1:${srv.address().port}/`);
  const info = await p.evaluate(() => { const m = document.documentElement.outerHTML.match(/<!--BODYINFO (.*?)-->/); return m && JSON.parse(m[1]); });
  const cdp = await p.context().newCDPSession(p);
  const close = b.close.bind(b);
  b.close = async () => { await close(); srv.close(); };
  return {b, p, cdp, info, srv};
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
// one notch of the mouse wheel over the game (dy > 0: down, the next gun), with the pointer at the arena's centre
// (opts.stay: where it is, so the look doesn't move)
async function wheel(t, dy = 100, opts = {}) {
  if (!opts.stay) { const A = await arena(t); await t.p.mouse.move(A.cx, A.cy); }
  await t.p.mouse.wheel(0, dy); await t.p.waitForTimeout(350);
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

// the page px to put the cursor at to aim at world point pt (the aim is the ray through the cursor). A point outside
// the screen's middle (behind, or where the turning zones are) is first brought into it: the cursor hovers the zone on
// its side (left/right turns, top/bottom tilts) until it is. Throws if it can't.
async function aim(t, pt) {
  const c = t.info.consts, A = await arena(t), mx = c.VW / 2 - c.ZX - 15, my = c.VH / 2 - c.ZY - 15;
  for (let k = 0; k < 80; k++) {
    const [x, y, front] = await project(t, pt);
    const sx = (x - A.cx) / A.u, sy = (y - A.cy) / A.u;
    if (front && Math.abs(sx) < mx && Math.abs(sy) < my) return [x, y];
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

module.exports = {open, openParts, closeAll, state, hold, tap, wheel, gun, startLog, stopLog, arena, look, project, aim, face, click, press};
