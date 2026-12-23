// runab.js a.html b.html [...] [-n rounds=8]: whole runs, load to HALT, of several CPU-only pages (gen_css.py without UI=1) of one program, in
// turn in one browser. Per page: the main thread's CPU time (CDP Performance in threadTicks: all tasks, and style and layout alone) from the
// page's load to its HALT, as medians, and the median ratio to the first page's run of the same round (IQR); the wall time; the layouts. CPU
// time because other processes' load moves the clock's 2-5x (chainab.js). Give the first page twice for the noise. IMG=image.json: the console
// is checked against the image's expected output, and every page's steps against the first's. An editor page (gen_css.py UI=1) works too: Run is
// pressed 6 s after its load, the time counts from there, and the compile (Run to compiled) and the rest are given apart. Harness only.
const path = require('path'), fs = require('fs');
const { launch, fileUrl } = require(path.join(__dirname, '..', '..', 'tools', 'browser.js'));
const { consoleCodes, gridRows } = require(path.join(__dirname, '..', '..', 'tools', 'page.js'));
(async () => {
  const args = process.argv.slice(2), k = args.indexOf('-n'), N = k < 0 ? 8 : +args.splice(k, 2)[1];
  const im = process.env.IMG ? JSON.parse(fs.readFileSync(process.env.IMG)) : null, b = await launch({}), P = args.map(pg => ({ pg, r: [], bad: [] }));
  // (each round in a random order, each page in a context, so a process, of its own: in turn, the page after a slow one inherited its garbage: 1.18x for the same page)
  for (let i = 0; i < N + 1; i++) for (const q of P.map(q => [Math.random(), q]).sort((a, b) => a[0] - b[0]).map(x => x[1])) {
    const cx = await b.newContext({ viewport: { width: 1200, height: 800 } }), p = await cx.newPage(), cdp = await cx.newCDPSession(p);
    await cdp.send('Performance.enable', { timeDomain: 'threadTicks' });
    const get = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(m => [m.name, m.value]));
    await p.goto(fileUrl(q.pg)); const ui = await p.evaluate(() => !!document.querySelector('#run')); if (ui) await p.waitForTimeout(6000);
    const m0 = await get(), t0 = Date.now(); let s, mc = null, tc = 0; if (ui) await p.click('.runbtn');
    do { await p.waitForTimeout(100); s = await p.evaluate(() => { const c = getComputedStyle(document.querySelector('#cpu')); return { steps: +c.getPropertyValue('--steps'), halt: +c.getPropertyValue('--isHALT'),
        cc: +/compiled|error/.test(getComputedStyle(document.querySelector('.cstv') || document.body, '::before').content) }; }); if (s.cc && !mc) { mc = await get(); tc = Date.now() - t0; } } while (s.halt !== 1 && Date.now() - t0 < 120000);
    const m1 = await get(), wall = Date.now() - t0, d = n => 1000 * (m1[n] - m0[n]);
    const out = im && gridRows(await consoleCodes(p), im.rows, im.cols).join('\n').replace(/\s+$/, '');
    if (s.halt !== 1) q.bad.push('no HALT'); if (im && out !== im.expected.replace(/\s+$/, '')) q.bad.push('console ' + JSON.stringify(out.slice(0, 60)));
    if (i > 0) q.r.push({ task: d('TaskDuration'), style: d('RecalcStyleDuration'), layout: d('LayoutDuration'), wall, n: m1.LayoutCount - m0.LayoutCount, steps: s.steps,
      ...(ui && mc ? { comp: 1000 * (mc.TaskDuration - m0.TaskDuration), run: 1000 * (m1.TaskDuration - mc.TaskDuration), wcomp: tc, wrun: wall - tc } : {}) });
    await cx.close();
  }
  const Q = (a, f) => { const v = [...a].sort((x, y) => x - y); return v[Math.min(v.length - 1, Math.floor(f * v.length))]; };
  for (const q of P) { const m = n => Q(q.r.map(x => x[n]), .5), ratio = n => { const r = q.r.map((x, i) => x[n] / P[0].r[i][n]); return `${Q(r, .5).toFixed(3)} (${Q(r, .25).toFixed(3)}-${Q(r, .75).toFixed(3)})`; };
    if (m('steps') !== Q(P[0].r.map(x => x.steps), .5)) q.bad.push(`steps ${m('steps')}`);
    console.log(`${path.basename(q.pg).padEnd(28)} ${q.bad.length ? 'WRONG ' + [...new Set(q.bad)].join('; ') : 'ok'}  steps ${m('steps')} layouts ${m('n')}  CPU ms: tasks ${m('task').toFixed(0)} style ${m('style').toFixed(0)} layout ${m('layout').toFixed(0)}  wall ${m('wall')}  ratio: tasks ${ratio('task')} style ${ratio('style')} wall ${ratio('wall')}` +
      (q.r[0]?.comp === undefined ? '' : `\n${''.padEnd(28)} compile: CPU ${m('comp').toFixed(0)} ms ${ratio('comp')} wall ${m('wcomp')} ${ratio('wcomp')}  then run: CPU ${m('run').toFixed(0)} ms ${ratio('run')} wall ${m('wrun')} ${ratio('wrun')}`)); }
  await b.close();
})();
