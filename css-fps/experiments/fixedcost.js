// fixedcost.js a.html b.html ...: main-thread CPU ms per second of the page's clock, for the same work each time: the clock is
// moved by one frame of FPS=60,20 per animation frame (as pacing.js), so every run is the same walk with the same steps
// whatever the load (lowend.js's pergame divides by how far a loaded page got: the same page twice came out 16% apart).
// A frame runs two steps at most: at 20 fps RATE 30 plays in real time and RATE 60 at 0.67x (viewsteps.js, HZ=20 walk).
// SCENE=walk (default), moving (the stack thrown up: every body awake), hold (walking with a body held), idle.
// Q=min (the preset), ROUNDS=6 interleaved, SEC=2. Prints the lower quartile (other jobs only add CPU time) and its ratio
// to the first page's; give a page twice for the noise. On this machine pin it to the fast cores (taskset -c 0-7):
// unpinned, the same page came out 0.7-1.6x. Harness only.
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const pages = process.argv.slice(2), Q = process.env.Q || 'min', ROUNDS = +(process.env.ROUNDS || 6), SEC = +(process.env.SEC || 2), SCENE = process.env.SCENE || 'walk';
const med = a => { const s = [...a].sort((x, y) => x - y), n = s.length; return n % 2 ? s[n >> 1] : (s[n / 2 - 1] + s[n / 2]) / 2; };
const INI = {walk: {ix0: 450, iz0: 480}, idle: {}, hold: {ix0: 450, iz0: 480, ix4: 450, iz4: 330},
  moving: Object.fromEntries([1, 2, 3, 4, 5, 6].flatMap(i => [[`iy${i}`, -330], [`ivy${i}`, -200], [`isc${i}`, 0]]))};
async function one(page, fps) {
  const t = await L.openAt(page, INI[SCENE], {viewport: {width: 1280, height: 720}});
  if (Q !== 'hi') await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, Q);
  await t.p.waitForTimeout(1500);
  if (SCENE === 'hold') { await L.click(t, ...await L.aim(t, [450, -18, 330])); await L.waitPhys(t, 1); }
  const ctl = {}, key = SCENE === 'walk' || SCENE === 'hold' ? L.hold(t, 'ArrowUp', 60000, {ctl, delay: 0}) : null;
  const run = n => t.p.evaluate(([fps, n, reset]) => new Promise(res => { const clk = document.getElementById('LT').getAnimations().find(a => a.animationName === 'clk'), app = document.getElementById('app'); clk.pause();
    const t0 = clk.currentTime; let k = 0; if (reset) app.style.setProperty('--rst', 1);
    const f = () => { if (k === 3) app.style.removeProperty('--rst'); if (++k > n) return res(); clk.currentTime = t0 + k * 1000 / fps; requestAnimationFrame(f); }; requestAnimationFrame(f); }), [fps, n, SCENE === 'moving']);
  await run(Math.round(0.3 * fps));
  const {events} = await T.record(t.p, {browser: true, categories: 'devtools.timeline,toplevel'}, () => run(Math.round(SEC * fps)));
  ctl.stop = true; if (key) await key; await t.b.close();
  const mt = events.find(e => e.name === 'UpdateLayoutTree');
  return events.filter(e => e.ph === 'X' && e.tid === mt.tid && e.pid === mt.pid && e.name === 'ThreadControllerImpl::RunTask').reduce((s, e) => s + (e.tdur || 0) / 1000, 0) / SEC;
}
(async () => {
  for (const fps of (process.env.FPS || '60,20').split(',').map(Number)) {
    const v = pages.map(() => []);
    for (let r = 0; r < ROUNDS; r++) for (let j = 0; j < pages.length; j++) { const k = (r + j) % pages.length; v[k].push(await one(pages[k], fps)); }
    const low = v.map(a => [...a].sort((x, y) => x - y)[a.length >> 2]);
    for (let k = 0; k < pages.length; k++) console.log(`${SCENE} Q=${Q} ${fps} fps ${pages[k].padEnd(22)} ${low[k].toFixed(0)} ms per clock second (median ${med(v[k]).toFixed(0)}, least ${Math.min(...v[k]).toFixed(0)}); ratio ${(low[k] / low[0]).toFixed(2)}`);
  }
  process.exit(0);
})().catch(e => { console.error(e); process.exit(2); });
