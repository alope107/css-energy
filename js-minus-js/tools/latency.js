// latency.js page.xhtml [rounds] — how fast the page answers the pointer (harness only; ab.js -p reads its fields). Each
// round, on a page just loaded: a real press of Run (80 ms) with the editor focused before, then the pointer wanders between
// the button, the editor and the page while the program compiles and runs, then Edit is pressed on the running program,
// then the pointer wanders again after a short program's HALT. Prints one JSON line of medians:
//   runPaint / editPaint: release -> the display showing the first frame made after it; runPress / editPress: the same for the
//   press (a trace: Event Timing says later, it hears of the display only when the main thread is free again)
//   compiled: click -> compiled; compileMax: the longest pointer move in the compile; compileMove, runMove, haltMove: the median
//   pointer move (until the page has handled it: when its cursor shape changes); wrong: moves in the run where the element under
//   the pointer wasn't the page's own; lost: Edit presses that did nothing; steps: a second, while running.
const fs = require('fs'), os = require('os'), path = require('path'), { launch, fileUrl } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
const { quantile } = require(path.join(__dirname, '..', '..', 'shared', 'js', 'trace.js'));
const med = a => +quantile(a.filter(x => x != null), .5).toFixed(1);
(async () => {
  const [pg, rounds = '3'] = process.argv.slice(2), R = [];
  for (let r = 0; r < +rounds; r++) {
    const b = await launch(), p = await b.newPage({ viewport: { width: 1300, height: 950 } });
    await p.goto(fileUrl(pg), { timeout: 600000 }); await p.waitForTimeout(6000);     // (ENGINE_NOTES 113: Translate's capture)
    const box = async s => { const q = await p.locator(s).first().boundingBox(); return [q.x + q.width / 2, q.y + q.height / 2]; };
    const btn = await box('.runbtn'), ed = await box('.frame'), off = [btn[0] + 400, btn[1]];
    const st = () => p.evaluate(() => { const c = getComputedStyle(document.querySelector('#cpu')); return { steps: +c.getPropertyValue('--steps'), halt: +c.getPropertyValue('--isHALT') === 1,
      status: getComputedStyle(document.querySelector('.cstv'), '::before').content, on: document.querySelector('#run').checked }; });
    const press = async () => { await p.mouse.move(...btn); await p.waitForTimeout(150); await p.mouse.down(); await p.waitForTimeout(80); await p.mouse.up(); };
    const tf = path.join(os.tmpdir(), `latency-${process.pid}.json`), trace = () => b.startTracing(p, { path: tf, categories: ['devtools.timeline', 'viz', 'benchmark'] });
    const shown = async () => { await b.stopTracing(); const ev = JSON.parse(fs.readFileSync(tf)).traceEvents.sort((x, y) => x.ts - y.ts); fs.unlinkSync(tf);
      return ['mousedown', 'mouseup'].map(n => { const e = ev.find(x => x.name === 'EventDispatch' && x.args.data?.type === n); if (!e) return null;
        const c = ev.find(x => x.name === 'Commit' && x.pid === e.pid && x.ts > e.ts), d = c && ev.find(x => x.name === 'Display::FrameDisplayed' && x.ts > c.ts); return d ? (d.ts - e.ts) / 1000 : null; }); };
    const wander = async until => { const ms = [], t0 = Date.now(); let i = 0, wrong = 0, s;
      do { const q = [btn, ed, off][i++ % 3], t = performance.now(); await p.mouse.move(q[0] + i % 5, q[1]); ms.push(performance.now() - t);
        if (i % 3 !== 0 && !await p.evaluate(([x, y]) => !!document.elementFromPoint(x, y)?.closest('#app'), q)) wrong++;
        s = await st(); } while (!until(s, Date.now() - t0) && Date.now() - t0 < 20000);
      return { ms, wrong, n: i, s, t: Date.now() - t0 }; };
    const o = {};
    await p.click('label[for=pk0]'); await p.click('#ed'); await p.waitForTimeout(200);
    await trace(); await press(); const c = await wander(s => /compiled|error/.test(s.status)); [o.runPress, o.runPaint] = await shown(); o.compiled = c.t; o.compileMove = med(c.ms); o.compileMax = Math.max(...c.ms);
    await wander(s => s.halt); await p.waitForTimeout(400); const h = await wander((s, t) => t > 1000); o.haltMove = med(h.ms);
    await press(); await p.waitForTimeout(400); await p.click('label[for=pk2]'); await p.waitForTimeout(150); await press();
    const w = await wander(s => s.steps > 60); o.compiled2 = w.t; const run = await wander((s, t) => t > 3000); o.runMove = med(run.ms); o.wrong = +(run.wrong / run.n).toFixed(2); o.steps = (run.s.steps - w.s.steps) / run.t * 1000;
    await trace(); await press(); await p.waitForTimeout(1000); [o.editPress, o.editPaint] = await shown(); o.lost = +(await st()).on;
    R.push(o); await b.close();
  }
  const out = {}; for (const k of Object.keys(R[0])) out[k] = k === 'lost' || k === 'wrong' ? +(R.reduce((a, o) => a + o[k], 0) / R.length).toFixed(2) : med(R.map(o => o[k]));
  console.log(JSON.stringify({ page: path.basename(pg), ...out }));
})().catch(e => { console.error(e); process.exit(2); });
