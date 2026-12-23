// chainab.js a.html b.html [...] [-n rounds=60]: chainbench.js for several BENCH=1 pages at once, pass by pass in turn, in one browser. The time
// is the main thread's CPU time in style recalculation (CDP RecalcStyleDuration in threadTicks), not the clock's: other processes' load comes and
// goes over seconds, and on a machine with 60 runnable threads on 16 a pass's clock time went from 16 to 112 ms. What load leaves in CPU time
// (shared caches, the sibling thread, the clock rate) hits every page alike. Give the first page twice for the noise. Prints, per page, whether
// the end state is page.html.json's, the median, lower quartile and least ms a pass, the median ratio to the first page's pass of the same
// round (IQR), and the ratio of the lower quartiles. Harness only.
const path = require('path'), fs = require('fs');
const { launch, fileUrl } = require(path.join(__dirname, '..', '..', 'tools', 'browser.js'));
(async () => {
  const args = process.argv.slice(2), k = args.indexOf('-n'), N = k < 0 ? 60 : +args.splice(k, 2)[1];
  const b = await launch({}), P = [];
  for (const pg of args) {
    const p = await b.newPage({ viewport: { width: 400, height: 300 } }); await p.goto(fileUrl(pg));
    const want = JSON.parse(fs.readFileSync(pg + '.json')), cdp = await p.context().newCDPSession(p);
    await cdp.send('Performance.enable', { timeDomain: 'threadTicks' });
    const cpu = async () => 1000 * (await cdp.send('Performance.getMetrics')).metrics.find(m => m.name === 'RecalcStyleDuration').value;
    P.push({ pg, p, want, cpu, t: [], bad: await p.evaluate(want => { const root = document.querySelector('#root'), c = getComputedStyle(document.querySelector('.end'));
      window.s0 = +root.style.getPropertyValue('--steps'); window.trial = i => { root.style.setProperty('--steps', String(s0 + 1000 * i)); return +c.getPropertyValue('--steps'); };
      return ['pc', 'sp', 'fp', 'steps'].filter(n => want[n] !== undefined && +c.getPropertyValue('--' + n) !== want[n]).map(n => `${n} ${c.getPropertyValue('--' + n)}/${want[n]}`); }, want) });
  }
  for (let i = 1; i <= N + 3; i++) for (let j = 0; j < P.length; j++) {
    const q = P[(i + j) % P.length], t0 = await q.cpu(), s = await q.p.evaluate(i => trial(i), i % 400), ms = await q.cpu() - t0;
    if (s !== q.want.steps + 1000 * (i % 400)) q.bad.push(`trial ${i}: steps ${s}`);
    if (i > 3) q.t.push(ms);
  }
  const Q = (a, f) => { const v = [...a].sort((x, y) => x - y); return v[Math.min(v.length - 1, Math.floor(f * v.length))]; };
  for (const q of P) { const r = q.t.map((x, i) => x / P[0].t[i]);
    console.log(`${path.basename(q.pg).padEnd(30)} ${q.bad.length ? 'WRONG ' + q.bad.slice(0, 2) : 'ok'}  median ${Q(q.t, .5).toFixed(2)} ms, q1 ${Q(q.t, .25).toFixed(2)}, min ${Q(q.t, 0).toFixed(2)}  ratio ${Q(r, .5).toFixed(3)} (${Q(r, .25).toFixed(3)}-${Q(r, .75).toFixed(3)}), of the q1s ${(Q(q.t, .25) / Q(P[0].t, .25)).toFixed(3)}`); }
  await b.close();
})();
