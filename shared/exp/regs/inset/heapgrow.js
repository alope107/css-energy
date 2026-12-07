// heapgrow.js page.html [secs=40] — the embedder (Oilpan) heap every 2 s while the page runs, no script beyond the poll:
// does a GC ever come on its own? Also frames per 2 s.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => {
  const [pg, secs = '40'] = process.argv.slice(2);
  const b = await B.launch(); const p = await b.newPage({ viewport: { width: 400, height: 300 } });
  await p.goto('file://' + require('path').resolve(pg));
  const cdp = await p.context().newCDPSession(p); await cdp.send('Performance.enable');
  const out = [];
  for (let t = 0; t < +secs; t += 2) {
    await p.waitForTimeout(2000);
    const h = await cdp.send('Runtime.getHeapUsage'); const m = await cdp.send('Performance.getMetrics');
    const g = n => (m.metrics.find(x => x.name === n) || {}).value;
    out.push(`${t + 2}s ${(h.embedderHeapUsedSize / 1e6).toFixed(0)}MB frames=${g('Frames')}`);
  }
  console.log(out.join(' | '));
  await b.close();
})();
