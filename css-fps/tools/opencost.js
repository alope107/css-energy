// opencost.js page.html[+extra.css]: what a portal's opening costs, for ab.js (harness only):
//   node ../shared/js/ab.js -p main 'node tools/opencost.js {}' a.html b.html
// Two portals side by side on the back wall, both in view, A placed by a real rift shot.
//   MODE=first (default)  B is placed and has no partner yet: both windows appear
//   MODE=move             a pair is open and A is shot to a new place
//   MODE=idle             a pair is open, no shot: the floor to compare with; MODE=one: B alone, no shot
// CPU ms (thread time: other jobs' load doesn't count, though it cuts the frames) over MS (default 650) ms from the frame
// the shot landed on; medians of N shots on one page (default 5; first: 1, a page load each):
//   first  the longest main-thread task: the frame the shot lands on; main: the main thread's other work, per frame it drew
//   style  the style recalcs in it, per frame; draw: the median draw (Display::DrawAndSwap; software compositing)
//   elems1, elems  elements restyled in the shot's frame, and per frame after it (counts: load can't change them)
//   raster the raster tasks, all of them; fps: the page's frames (wall time: load counts)
// Q=min|lo|med: a quality preset; VW=640: the viewport's width (small, so a busy machine still draws enough frames).
// SHOTS=dir: no numbers; the opening held at AT=0,50,... ms (its animations paused there) and saved as dir/<ms>.jpg.
// HELD=1: the draw alone, load-proof: ms per draw of the opening held at each AT (and `held`, their mean).
// (Not under begin-frame control, as experiments/step60.js: Chrome 159 hangs there when a compositor animation starts.)
const fs = require('fs'), path = require('path');
const L = require('./lib.js');
const T = require('../../shared/js/trace.js');
const E = process.env, MODE = E.MODE || 'first', MS = +(E.MS || 650), VW = +(E.VW || (E.SHOTS || E.HELD ? 1280 : 640));
const B_ = {iPBs: 5, iPBx: 300, iPBy: -80, iPBz: -560}, A_ = {iPAs: 5, iPAx: 40, iPAy: -80, iPAz: -560};
(async () => {
  const [src, css] = process.argv[2].split('+');
  let page = src;
  if (css) fs.writeFileSync(page = path.join(path.dirname(src), `_oc${process.pid}.html`), fs.readFileSync(src, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
  const t = await L.openAt(page, {...B_, ...(MODE === 'first' || MODE === 'one' ? {} : A_), ix0: 220, iz0: 60}, {viewport: {width: VW, height: VW * 9 / 16}});
  if (css) fs.unlinkSync(page);
  if (E.Q) await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, E.Q);
  await L.ready(t); await L.gun(t, 1);
  const [x, y] = await L.aim(t, [140, -80, -560]), shot = MODE === 'first' || MODE === 'move';
  await t.p.mouse.move(x, y); await t.p.waitForTimeout(400);
  const press = async () => { await t.p.mouse.down(); await t.p.waitForTimeout(120); await t.p.mouse.up(); };
  if (E.SHOTS || E.HELD) {
    // (caught as the shot starts them: a finished one that doesn't fill is no longer listed, and the partner's older ones
    // are at their end, and at its end a lid's are cancelled, so paused at once: only the endless ones, the rims and the lids, and those just started are held)
    await t.p.evaluate(shot => { const s = getComputedStyle(document.getElementById('LS')), par = () => Math.round(s.getPropertyValue('--PAn')), n0 = par(); let k = 0;
      const f = () => { if ((!shot || par() !== n0) && ++k === 2) window.__an = document.querySelector('.cam').getAnimations({subtree: true})
          .filter(a => a.timeline === document.timeline && (a.effect.getComputedTiming().endTime === Infinity || a.currentTime === null || a.currentTime < 120)), window.__an.forEach(a => a.pause()); else requestAnimationFrame(f); };
      requestAnimationFrame(f); }, shot);
    if (shot) await press();
    await t.p.waitForTimeout(1500); if (E.SHOTS) fs.mkdirSync(E.SHOTS, {recursive: true}); const held = {};
    for (const ms of (E.AT || '0,50,100,150,200,250,300,350,400,500,650').split(',').map(Number)) {
      await t.p.evaluate(ms => { for (const a of window.__an) { a.pause(); a.currentTime = ms; } }, ms);
      await L.frames(t.p, 3);
      if (E.HELD) {
        // (the same frame drawn again, all of it damaged, 24 times; the fastest quarter: the draws other jobs didn't slow)
        const {events} = await T.record(t.p, {browser: true, categories: 'viz,toplevel'}, () => t.p.evaluate(() => new Promise(r => { let k = 0;
          const f = () => { document.body.style.opacity = ++k % 2 ? '.999' : '.998'; if (k > 24) r(); else requestAnimationFrame(f); }; requestAnimationFrame(f); })));
        const gm = events.find(e => e.name === 'thread_name' && e.args.name === 'CrGpuMain'), X = events.filter(e => e.ph === 'X' && e.tdur), dr = X.filter(e => e.name === 'Display::DrawAndSwap');
        const v = E.GPU === '1' ? [X.filter(e => e.pid === gm.pid && e.tid === gm.tid && e.name === 'ThreadControllerImpl::RunTask').reduce((p, q) => p + q.tdur / 1000, 0) / dr.length]
          : dr.map(e => e.tdur / 1000).sort((p, q) => p - q);
        held[ms] = +v[v.length >> 2].toFixed(2); continue;
      }
      await t.p.screenshot({path: `${E.SHOTS}/${String(ms).padStart(4, '0')}.jpg`, quality: 90, type: 'jpeg'});
    }
    if (E.HELD) { const k = Object.keys(held); console.log(JSON.stringify({held: +(k.reduce((p, q) => p + held[q], 0) / k.length).toFixed(2), ...held})); }
    return t.b.close();
  }
  const rows = [], med = v => [...v].sort((p, q) => p - q)[v.length >> 1], r = v => +v.toFixed(2);
  for (let k = 0; k < (MODE === 'first' ? 1 : +(E.N || 5)); k++) {
    // (each shot of A lands somewhere else than the last)
    const [px, py] = await L.aim(t, [k % 2 ? 40 : 140, -80, -560]); await t.p.mouse.move(px, py); await t.p.waitForTimeout(500);
    const {events, result} = await T.record(t.p, {browser: true, categories: 'viz,cc,toplevel,devtools.timeline,blink.user_timing'}, async () => {
      // (armed before the press: read after it, the parity was already flipped and the shot "never landed")
      await t.p.evaluate(([ms, shot]) => { window.__open = new Promise(res => {
        const s = getComputedStyle(document.getElementById('LS')), par = () => Math.round(s.getPropertyValue('--PAn')), n0 = par(), w = performance.now(); let t0 = null, n = 0;
        const f = now => { if (t0 === null && (!shot || par() !== n0)) { t0 = now; performance.mark('open0'); } else if (t0 !== null) n++;
          if (t0 !== null && now - t0 >= ms) { performance.mark('open1'); res({n, ms: now - t0}); } else if (now - w > 10000) res(null); else requestAnimationFrame(f); };
        requestAnimationFrame(f); }); }, [MS, shot]);
      if (shot) await press();
      return t.p.evaluate(() => window.__open);
    });
    if (!result) throw new Error('the shot never landed');
    const mk = n => events.find(e => e.name === n && /user_timing/.test(e.cat)), a = mk('open0'), b = mk('open1');
    // (from the start of the frame the mark is in: its style is the shot's)
    const X = events.filter(e => e.ph === 'X' && e.ts + e.dur > a.ts && e.ts < b.ts), cpu = e => (e.tdur || 0) / 1000, sum = v => v.reduce((p, q) => p + cpu(q), 0);
    const main = e => e.pid === a.pid && e.tid === a.tid, tasks = X.filter(e => main(e) && e.name === 'ThreadControllerImpl::RunTask');
    const first = tasks.reduce((p, q) => cpu(q) > cpu(p) ? q : p), after = e => main(e) && !(e.ts >= first.ts && e.ts < first.ts + first.dur);
    rows.push({first: cpu(first), main: (sum(tasks) - cpu(first)) / Math.max(1, result.n - 1), style: sum(X.filter(e => after(e) && e.name === 'UpdateLayoutTree')) / Math.max(1, result.n - 1),
      draw: med(X.filter(e => e.name === 'Display::DrawAndSwap').map(cpu)) || 0, raster: sum(X.filter(e => e.name === 'RasterTask')),
      elems1: Math.max(...X.filter(e => main(e) && e.name === 'UpdateLayoutTree').map(e => e.args.elementCount || 0)),
      elems: X.filter(e => main(e) && e.name === 'UpdateLayoutTree').map(e => e.args.elementCount || 0).sort((p, q) => q - p).slice(1).reduce((p, q) => p + q, 0) / Math.max(1, result.n - 1),
      tiles: X.filter(e => e.name === 'RasterTask').length, fps: result.n / result.ms * 1000});
    if (E.SAVE) T.saveTrace(events, E.SAVE);
  }
  await t.b.close();
  console.log(JSON.stringify(Object.fromEntries(Object.keys(rows[0]).map(f => [f, r(med(rows.map(x => x[f])))]))));
})().catch(e => { console.error(e); process.exit(1); });
