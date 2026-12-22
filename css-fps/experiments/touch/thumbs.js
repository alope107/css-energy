// node experiments/touch/thumbs.js [thumbs.html]: two fingers on thumbs.html's pads (CDP touches), every reading against the finger:
//   where: the largest error of dx, dy (from the pad's middle), over random points, both fingers moving at once;
//   down: each pad's flag against its finger, through every order of landing and lifting, taps within one frame, and a
//     third finger on a pad in use (its thumb goes on).
// DPRS=1,2,2.625,… the screens tried: real device scales (--force-device-scale-factor, as a phone's: layout is in device px, and
// the reading is worked out in them); 'e2.625': Playwright's emulated one, which scales the picture only.
const path = require('path');
const B = require('../../../shared/js/browser.js').profile('physics');
const V = require('../../../shared/js/verdict.js')();
const page = path.resolve(process.argv[2] || path.join(__dirname, 'thumbs.html'));
const one = async spec => {
  const emu = spec[0] === 'e', dpr = +spec.replace('e', '');
  {
    const b = await B.launch(emu ? {} : {extraArgs: [`--force-device-scale-factor=${dpr}`, '--window-size=860,480']});
    const ctx = await b.newContext(emu ? {viewport: {width: 860, height: 390}, deviceScaleFactor: dpr, isMobile: true, hasTouch: true} : {viewport: null, hasTouch: true});
    const p = await ctx.newPage(); await p.goto('file://' + page);
    const cdp = await ctx.newCDPSession(p);
    const frames = n => p.evaluate(n => new Promise(r => { let k = 0; (function f() { ++k > n ? r() : requestAnimationFrame(f); })(); }), n);
    const mid = await p.evaluate(() => ['wA', 'wB'].map(i => { const r = document.getElementById(i).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }));
    const read = () => p.evaluate(() => ['A', 'B'].map(P => { const g = getComputedStyle(document.getElementById('w' + P));
      return {dx: +g.getPropertyValue('--dx'), dy: +g.getPropertyValue('--dy'), down: document.getElementById('s' + P).classList.contains('d') || document.getElementById('s' + P).className.animVal === 'd'}; }));
    const pts = {}; const send = type => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: Object.entries(pts).map(([id, q]) => ({x: q[0], y: q[1], id: +id}))});
    const down = async (id, q) => { pts[id] = q; await send('touchStart'); };
    const lift = async id => { const q = pts[id]; delete pts[id]; await cdp.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: [{x: q[0], y: q[1], id: +id}]}); };
    const rnd = (a, z) => a + (z - a) * Math.random();
    // where
    let worst = 0, sum = 0, n = 0, bad = [];
    const check = async (what, ids) => { await frames(3); const r = await read(); for (const i of ids) { const q = pts[i + 1], e = Math.max(Math.abs(r[i].dx - (q[0] - mid[i][0])), Math.abs(r[i].dy - (q[1] - mid[i][1])));
      sum += e; n++; if (e > worst) { worst = e; bad = [what, 'AB'[i], q[0] - mid[i][0], q[1] - mid[i][1], r[i]]; } } };
    for (let k = 0; k < 6; k++) {
      await down(1, [mid[0][0] + rnd(-60, 60), mid[0][1] + rnd(-60, 60)]); await check('landing', [0]);
      await down(2, [mid[1][0] + rnd(-60, 60), mid[1][1] + rnd(-60, 60)]); await check('second landing', [0, 1]);
      for (let j = 0; j < 6; j++) { pts[1] = [rnd(2, 600), rnd(5, 385)]; pts[2] = [rnd(260, 858), rnd(5, 385)]; await send('touchMove'); await check('moving', [0, 1]); }
      await lift(k % 2 + 1); await frames(2); await lift(2 - k % 2); await frames(2);
    }
    const px = emu ? 1 : dpr;     // (layout px per CSS px: the reading is whole layout px)
    V.ok(`where ${spec}`, worst * px < 2, `worst error ${(worst * px).toFixed(2)} device px, mean ${(sum / n * px).toFixed(2)} over ${n} readings${worst * px < 2 ? '' : ' ' + JSON.stringify(bad)}`);
    // down
    const seq = []; const flags = async want => { await frames(3); const r = await read(); seq.push([want, r.map(x => +x.down).join('')]); };
    const A = [mid[0][0], mid[0][1] - 30], C = [mid[1][0] + 30, mid[1][1]];
    await flags('00'); await down(1, A); await flags('10'); await down(2, C); await flags('11'); await lift(1); await flags('01'); await down(3, A); await flags('11');
    await lift(2); await flags('10'); await lift(3); await flags('00'); await down(2, C); await flags('01'); await down(1, A); await flags('11'); await lift(1); await flags('01'); await lift(2); await flags('00');
    // the ties: events between two frames (sent without waiting), a second finger on a pad in use
    const quick = async (...ev) => { await Promise.all(ev.map(f => f())); };
    const touch = (type, id, q) => () => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: [{x: q[0], y: q[1], id}]});
    for (let k = 0; k < 5; k++) { await quick(touch('touchStart', 1, A), touch('touchEnd', 1, A)); await flags('00'); }
    await down(1, A); await down(2, C); await flags('11'); await down(4, [A[0] + 20, A[1] + 50]); await flags('11');
    pts[1] = [A[0] - 37, A[1] + 5]; await send('touchMove'); await frames(3); const on = (await read())[0];
    seq.push(['moves on', Math.abs(on.dx + 37) < 2 && Math.abs(on.dy + 25) < 2 ? 'moves on' : `stopped at ${on.dx} ${on.dy}`]);
    await lift(4); await flags('11'); pts[1] = [A[0] + 41, A[1] + 9]; await send('touchMove'); await frames(3); const on2 = (await read())[0];
    seq.push(['still', Math.abs(on2.dx - 41) < 2 && Math.abs(on2.dy + 21) < 2 ? 'still' : `stopped at ${on2.dx} ${on2.dy}`]);
    await lift(1); await flags('01'); await lift(2); await flags('00');
    V.ok(`down ${spec}`, seq.every(([a, c]) => a === c), seq.map(s => s.join('=')).join(' '));
    await b.close();
  }
};
(async () => { const L = (process.env.DPRS || '1,1.5,2,2.608,2.625,2.75,2.8125,2.8875,3,3.5,4,e2.625').split(',');
  await Promise.all([0, 1, 2, 3].map(async () => { while (L.length) await one(L.shift()); })); V.done(); })();
