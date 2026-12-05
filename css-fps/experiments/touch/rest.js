// node experiments/touch/rest.js page.html: a thumb pushes the move pad up and rests 3 s, wobbling WOB px (default 0.3)
// each move, one move at a time (each waits for the page's ack, as a resting thumb's sparse moves do: Blink holds a
// lone non-cancelable move that left the slop region until 200 ms after the last one). Variants: the page as built,
// and with touch-action: none on html and body (no scroll gesture can start). Per run: moves the slider got, their
// intervals (median, max), value changes, and the share of frames the pad counted as held (its push in full or the
// gesture's hold: max(gnA, ghA) >= 0.5), and how far the player walked. NOMOVE=1: no moves while resting.
const L = require('../../tools/lib.js');
const WOB = +(process.env.WOB || 0.3), REST = +(process.env.REST || 3000);
(async () => {
  for (const v of (process.env.V || 'built,none').split(',')) {
    const t = await L.open(process.argv[2], {page: {viewport: {width: 915, height: 412}, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true}});
    const {p, cdp} = t; await p.waitForTimeout(2000);
    if (v === 'none') await p.addStyleTag({content: 'html,body{touch-action:none!important}'});
    const send = (type, q) => cdp.send('Input.dispatchTouchEvent', {type, touchPoints: q ? [{x: q[0], y: q[1], id: 0}] : []});
    const c = await p.evaluate(() => { const q = document.querySelector('.tpA>i').getBoundingClientRect(); return [q.left + q.width / 2, q.top + q.height / 2, q.width]; });
    await p.evaluate(() => { window.R = {mv: [], ch: 0, pc: 0, held: 0, fr: 0}; const i = document.getElementById('tpA'), lt = getComputedStyle(document.getElementById('LT'));
      i.addEventListener('touchmove', () => R.mv.push(performance.now()), {passive: true}); i.addEventListener('input', () => R.ch++); i.addEventListener('pointercancel', () => R.pc++);
      window.REC = false; (function f() { if (REC) { R.fr++; if (Math.max(+lt.getPropertyValue('--gnA'), +lt.getPropertyValue('--ghA')) >= 0.5) R.held++; } requestAnimationFrame(f); })(); });
    await send('touchStart', c); for (let k = 1; k <= 12; k++) await send('touchMove', [c[0], c[1] - 0.4 * c[2] * k / 12]);
    await p.waitForTimeout(300); await p.evaluate(() => { R.mv = []; R.ch = 0; R.held = 0; R.fr = 0; REC = true; }); const z0 = await L.state(p, ['X0', 'Z0']);
    const q = [c[0], c[1] - 0.4 * c[2]]; const t0 = Date.now(); let k = 0;
    if (process.env.NOMOVE) await p.waitForTimeout(REST);     // a phone's resting thumb: no moves at all
    else while (Date.now() - t0 < REST) { k++; await send('touchMove', [q[0] + Math.sin(k * 1.7) * WOB, q[1] + Math.cos(k * 2.3) * WOB]); }
    await p.evaluate(() => { REC = false; }); const z1 = await L.state(p, ['X0', 'Z0']); await send('touchEnd'); await p.waitForTimeout(400); const z2 = await L.state(p, ['X0', 'Z0']); await p.waitForTimeout(300); const z3 = await L.state(p, ['X0', 'Z0']); const R = await p.evaluate(() => R);
    const d = R.mv.slice(1).map((x, i) => x - R.mv[i]).sort((a, b) => a - b);
    console.log(`${v.padEnd(5)}: gesture ${R.pc ? 'started' : 'never started'}; resting ${REST / 1000} s, wobble ${WOB} px: ${R.mv.length} moves (${(R.mv.length / (REST / 1000)).toFixed(1)}/s), interval median ${d.length ? d[d.length >> 1].toFixed(0) : '-'} max ${d.length ? d[d.length - 1].toFixed(0) : '-'} ms; changes ${R.ch}; held ${R.fr ? (100 * R.held / R.fr).toFixed(0) : 0}% of ${R.fr} frames; walked ${Math.hypot(z1.X0 - z0.X0, z1.Z0 - z0.Z0).toFixed(0)} while resting, ${Math.hypot(z3.X0 - z2.X0, z3.Z0 - z2.Z0).toFixed(1)} in 300 ms from 0.4 s after the lift`);
    await t.b.close();
  }
})();
