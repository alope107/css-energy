// node experiments/touch/sticks.js [out/sticks.html]: the touch controls alone (sticks-page.py), every reading against the
// finger, at the device scales phones have:
//   where: the largest error of each stick's thumb and of a tap on the view, over random points, several fingers moving at once;
//   holes: every point where a finger may land is found to be its control's (elementFromPoint: the lookup a touch gets), at
//          random places and on halves, quarters and eighths of a device px, as touch panels report them; both sensors of a pair;
//   down:  each stick's thumb against its finger through every order of landing and lifting; touches between two frames; a
//          second finger on a stick in use; fire, swap and taps on the view meanwhile.
// DPRS=1,2,2.625,… the scales tried: real ones (--force-device-scale-factor, as a phone's: layout is in device px, and the
// readings are worked out in them); 'e2.625': Playwright's emulated one, which scales the picture only.
const path = require('path');
const B = require('../../../shared/js/browser.js').profile('physics');
const V = require('../../../shared/js/verdict.js')();
const page = path.resolve(process.argv[2] || path.join(__dirname, '../../out/sticks.html'));
const one = async spec => {
  const emu = spec[0] === 'e', dpr = +spec.replace('e', '');
  const b = await B.launch(emu ? {} : {extraArgs: [`--force-device-scale-factor=${dpr}`, '--window-size=860,480']});
  const ctx = await b.newContext(emu ? {viewport: {width: 860, height: 390}, deviceScaleFactor: dpr, isMobile: true, hasTouch: true} : {viewport: null, hasTouch: true});
  const p = await ctx.newPage(); await p.goto('file://' + page);
  const cdp = await ctx.newCDPSession(p);
  const frames = n => p.evaluate(n => new Promise(r => { let k = 0; (function f() { ++k > n ? r() : requestAnimationFrame(f); })(); }), n);
  const {mid, W, H, btn, vw} = await p.evaluate(() => { const c = q => { const r = document.querySelector(q).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
    return {mid: {A: c('.skA .skb'), B: c('.skB .skb'), V: c('.vs')}, W: innerWidth, H: innerHeight, vw: document.querySelector('.vs').getBoundingClientRect().width, btn: {F: c('.tbF'), S: c('.tbS')}}; });
  // where each control says its finger is, px from its middle; null: no finger
  const read = () => p.evaluate(() => { const g = (q, ...n) => { const s = getComputedStyle(document.querySelector(q)); return n.map(k => +s.getPropertyValue(k)); };
    const r = {}; for (const P of 'AB') { const [x, y, th] = g('.sk' + P, '--skp', '--skq', '--th' + P); r[P] = Math.abs(th) > .1 ? [x, y] : null; }     // (a register reads back a hair off: 0 isn't always 0; a finger's is 1 / the scale)
     r.V = g('.vs', '--vx', '--vy'); r.n = Math.round(g('.cnt', '--thP')[0]); return r; });
  const pts = {}, send = (type, ...ids) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: ids.map(id => ({x: pts[id][0], y: pts[id][1], id: +id}))});
  const down = async (id, q) => { pts[id] = q; await send('touchStart', ...Object.keys(pts)); };
  const move = () => send('touchMove', ...Object.keys(pts));
  const lift = async id => { await send('touchEnd', id); delete pts[id]; };
  const off = (P, x, y) => [mid[P][0] + x, mid[P][1] + y], rnd = (a, z) => a + (z - a) * Math.random();
  const err = (r, P, q) => r[P] ? Math.max(Math.abs(r[P][0] - (q[0] - mid[P][0])), Math.abs(r[P][1] - (q[1] - mid[P][1]))) : 1e9;
  // where
  let worst = 0, sum = 0, n = 0, bad = null; const px = emu ? 1 : dpr;      // (layout px per CSS px: a reading is whole layout px)
  const check = async (what, ids) => { await frames(3); const r = await read(); for (const [id, P] of Object.entries(ids)) { const e = err(r, P, pts[id]) * px; sum += e; n++; if (!(e <= worst)) { worst = e; bad = [what, P, pts[id][0] - mid[P][0], pts[id][1] - mid[P][1], r[P]]; } } };
  for (let k = 0; k < 6; k++) {
    await down(1, off('A', rnd(-70, 70), rnd(-70, 70))); await check('landing', {1: 'A'});
    await down(2, off('B', rnd(-70, 70), rnd(-70, 70))); await check('second landing', {1: 'A', 2: 'B'});
    let q; do q = [mid.V[0] + rnd(-.49, .49) * vw, rnd(70, H - 20)]; while (Object.entries({A: mid.A, B: mid.B, F: btn.F, S: btn.S}).some(([P, c]) => Math.hypot(q[0] - c[0], q[1] - c[1]) < (P < 'C' ? 112 : 36)));
    await down(3, q); await check('a tap on the view', {1: 'A', 2: 'B', 3: 'V'}); await lift(3);
    for (let j = 0; j < 6; j++) { pts[1] = [rnd(2, W - 2), rnd(2, H - 2)]; pts[2] = [rnd(2, W - 2), rnd(2, H - 2)]; await move(); await check('moving', {1: 'A', 2: 'B'}); }
    await lift(k % 2 + 1); await frames(2); await lift(2 - k % 2); await frames(2);
  }
  V.ok(`where ${spec}`, worst < 2, `worst error ${worst.toFixed(2)} device px, mean ${(sum / n).toFixed(2)} over ${n} readings${worst < 2 ? '' : ' ' + JSON.stringify(bad)}`);
  // holes
  const H1 = await p.evaluate(([mid, px]) => {
    const miss = {}; let n = 0; const app = document.querySelector(".vs").getBoundingClientRect();     // (the view: beside it, on a screen of another shape, nothing takes a tap)
    const spots = {A: 100, B: 100, V: 0}, grid = [0, 2, 4, 8], svg = [...document.querySelectorAll('svg.tl')], was = svg.map(s => s.getAttribute('class'));
    for (const turn of 'pq') {
      if (turn === 'q') svg.forEach(s => { const t = s.firstChild.getAttribute('to'); if (/on[ABV]$/.test(t)) s.setAttribute('class', t); });      // (as the flip makes it)
      for (const P in spots) for (let i = 0; i < 24000; i++) {
        const a = Math.random() * 7, q = Math.sqrt(Math.random()) * spots[P]; let x = spots[P] ? mid[P][0] + q * Math.cos(a) : app.x + 1 + Math.random() * (app.width - 2), y = spots[P] ? mid[P][1] + q * Math.sin(a) : app.y + 1 + Math.random() * (app.height - 2);
        const g = grid[i % 4]; if (g) { x = Math.round(x * px * g) / g / px; y = Math.round(y * px * g) / g / px; }
        if (x < 1 || y < 1 || x > innerWidth - 1 || y > innerHeight - 1) continue;
        const id = (document.elementFromPoint(x, y) || {}).id; n++;
        if (P === 'V' ? !id || id === 'app' : id !== turn + P) (miss[turn + P] = miss[turn + P] || []).push([x, y, id]);
      } }
    svg.forEach((s, k) => s.setAttribute('class', was[k]));
    return {n, miss};
  }, [mid, px]);
  V.ok(`holes ${spec}`, !Object.keys(H1.miss).length, Object.keys(H1.miss).length ? Object.entries(H1.miss).map(([k, a]) => `${k}: ${a.length}, at ${JSON.stringify(a.slice(0, 3))}`).join('; ') : `${H1.n} points, each its control's`);
  // down
  const seq = [], at = (r, P) => !r[P] ? '0' : Object.entries(pts).some(([, q]) => err(r, P, q) < 2) ? '1' : 'X';       // (X: on, but at no finger)
  const flags = async (want, why = '') => { await frames(4); const r = await read(); seq.push([why + want, why + at(r, 'A') + at(r, 'B')]); };
  const A = off('A', 0, -30), C = off('B', 30, 0);
  await flags('00'); await down(1, A); await flags('10'); await down(2, C); await flags('11'); await lift(1); await flags('01'); await down(3, A); await flags('11');
  await lift(2); await flags('10'); await lift(3); await flags('00'); await down(2, C); await flags('01'); await down(1, A); await flags('11'); await lift(1); await flags('01'); await lift(2); await flags('00');
  const ev = (type, id, q) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: [{x: q[0], y: q[1], id}]}), quick = (...e) => Promise.all(e.map(f => f()));
  for (let k = 0; k < 4; k++) { await quick(() => ev('touchStart', 1, A), () => ev('touchEnd', 1, A)); await flags('00', 'tap '); }
  await down(2, C); await down(1, A);
  for (let k = 1; k <= 3; k++) { const q = off('A', 12 * k, -30); await quick(() => ev('touchEnd', 1, pts[1]), () => ev('touchStart', 1, q)); pts[1] = q; await flags('11', 'flicker '); }
  await down(4, off('A', -60, 50)); await flags('11', 'palm '); pts[1] = off('A', -37, 5); await move(); await flags('11', 'palm '); await lift(4); pts[1] = off('A', 41, 9); await move(); await flags('11', 'palm '); const r1 = await read(); seq.push(['A at its thumb', err(r1, 'A', pts[1]) < 2 ? 'A at its thumb' : `A at ${r1.A}`]);
  for (const [what, q, bit] of [['fire', btn.F, 1], ['swap', btn.S, 2], ['view', off('V', 0, -40), 4]]) { const a = (await read()).n; await quick(() => ev('touchStart', 9, q), () => ev('touchEnd', 9, q)); await frames(3); const z = (await read()).n; seq.push([`${what} ${bit}`, `${what} ${a ^ z}`]); await flags('11', what + ' '); }
  await lift(1); await flags('01'); await lift(2); await flags('00');
  const wrong = seq.filter(([a, c]) => a !== c);
  V.ok(`down ${spec}`, !wrong.length, wrong.length ? wrong.map(([a, c]) => `wanted ${a}, got ${c}`).join('; ') : `${seq.length} states, all as the fingers`);
  await b.close();
};
(async () => { const L = (process.env.DPRS || '1,1.5,2,2.608,2.625,2.75,2.8125,2.8875,3,3.5,4,e2.625').split(',');
  await Promise.all([0, 1, 2, 3].map(async () => { while (L.length) await one(L.shift()); })); V.done(); })();
