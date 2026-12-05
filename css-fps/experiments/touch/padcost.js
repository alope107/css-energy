// node experiments/touch/stickcost.js out/riftlab.html: on a touch-emulated phone, style per pass and fps while walking
// with the left pad (a finger jiggling, as a resting thumb does) vs with W (the same page, interleaved rounds)
const L = require('../../tools/lib.js'); const T = require('../../../shared/js/trace.js');
const PAGE = {viewport: {width: 915, height: 412}, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true};
(async () => { const t = await L.open(process.argv[2], {page: PAGE}); const {p, cdp} = t; await p.waitForTimeout(2500);
 const Tc = (type, pts) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: pts.map(([x, y], i) => ({x, y, id: i}))});
 const r = await p.evaluate(() => { const b = document.querySelector('.tpA>i').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; });
 const frames = ms => p.evaluate(ms => new Promise(res => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < ms) requestAnimationFrame(f); else res(n / ms * 1000); }; requestAnimationFrame(f); }), ms);
 const stick = async () => { await Tc('touchStart', [r]); let go = true; const jig = (async () => { let k = 0; while (go) { k++; await Tc('touchMove', [[r[0] + (k % 2) * 0.6, r[1] - 60 + (k % 2) * 0.6]]); await p.waitForTimeout(16); } })();
   const f = await frames(1500); go = false; await jig; await Tc('touchEnd', []); return f; };
 const key = async () => (await Promise.all([frames(1500), L.hold(t, 'w', 1600)]))[0];
 const res = {pad: [], key: []};
 for (let round = 0; round < 4; round++) for (const [n, fn] of [['pad', stick], ['key', key]]) {
   const {events, result} = await T.record(p, {categories: T.CATS.timeline}, fn); const st = T.durations(events, 'UpdateLayoutTree');
   res[n].push([result, T.median(st)]); await p.waitForTimeout(1200); }
 for (const n in res) console.log(n.padEnd(6), res[n].map(([f, s]) => `${f.toFixed(0)} fps / ${s.toFixed(2)} ms`).join('  '));
 await t.b.close(); })();
