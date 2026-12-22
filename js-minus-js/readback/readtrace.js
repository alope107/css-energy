// readtrace.js page.xhtml [-v]: what the read costs in main-thread CPU time (tdur: other processes' load barely moves it). Loads the
// page, focuses the editor, traces a mousedown on Run (which blurs the editor: the read ahead; Run stays unpressed for 1.5 s, so
// the compile isn't in it), and sums its style recalcs and layouts. -v: every pass. Prints one JSON line. (Harness only.)
const path = require('path'), { launch, fileUrl } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
(async () => {
  const b = await launch(), p = await b.newPage({ viewport: { width: 1300, height: 950 } });
  await p.goto(fileUrl(process.argv[2]), { timeout: 600000 }); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(+(process.env.PRE || 6000));
  await p.click('#ed'); await p.waitForTimeout(400);
  const r = await (await p.$('.runbtn')).boundingBox(); await p.mouse.move(r.x + 9, r.y + 9); await p.waitForTimeout(200);
  await b.startTracing(p, { categories: ['devtools.timeline', 'blink', 'disabled-by-default-devtools.timeline'] });
  await p.mouse.down(); await p.waitForTimeout(1500);
  const ev = JSON.parse(await b.stopTracing()).traceEvents; await b.close();
  const want = ev.filter(e => e.ph === 'X' && (e.name === 'UpdateLayoutTree' || e.name === 'Layout')).sort((x, y) => x.ts - y.ts), t0 = want[0].ts;
  const sum = n => want.filter(e => e.name === n).reduce((a, e) => a + (e.tdur || 0) / 1000, 0);
  if (process.argv[3]) for (const e of want) console.log(((e.ts - t0) / 1000).toFixed(1).padStart(8), e.name.padEnd(17), ((e.tdur || 0) / 1000).toFixed(2).padStart(7), 'ms', e.args.elementCount ?? (e.args.beginData ? `${e.args.beginData.dirtyObjects}/${e.args.beginData.totalObjects}` : ''));
  console.log(JSON.stringify({ styleMs: +sum('UpdateLayoutTree').toFixed(1), layoutMs: +sum('Layout').toFixed(1), totalMs: +(sum('UpdateLayoutTree') + sum('Layout')).toFixed(1), passes: want.filter(e => e.name === 'Layout').length }));
})();
