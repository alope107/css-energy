// prof.js — where a register page's main-thread time goes (self times per frame, CATS.frames)
//   NODE_PATH=… taskset -c 4,5 node prof.js page.html [ms]
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const { record, selfTime, CATS } = require('/workspaces/css-energy/shared/js/trace.js');
(async () => {
  const b = await B.launch(); const p = await b.newPage({ viewport: { width: 800, height: 600 } });
  await p.goto('file://' + require('path').resolve(process.argv[2])); await p.waitForTimeout(1000);
  const dur = +(process.argv[3] || 1500);
  const { events, result: frames } = await record(p, { categories: CATS.frames }, () => p.evaluate(d => new Promise(r => {
    let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < d) requestAnimationFrame(f); else r(n); }; requestAnimationFrame(f); }), dur));
  const rows = selfTime(events).sort((a, b) => b[2] - a[2]).slice(0, 18);
  console.log(process.argv[2], 'frames', frames, 'fps', (frames / dur * 1000).toFixed(1));
  for (const [n, t, s, c] of rows) console.log('  ', n.padEnd(52), 'self/fr', (s / frames).toFixed(2), 'tot/fr', (t / frames).toFixed(2), 'n/fr', (c / frames).toFixed(1));
  await b.close();
})();
