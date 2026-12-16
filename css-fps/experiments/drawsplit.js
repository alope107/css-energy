// drawsplit.js page.html[+x.css]: what the compositor's draw (Display::DrawAndSwap) is made of while walking (Q=min
// default): the events nested in it on the viz thread, thread ms per drawn frame. Harness only.
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const [p, css] = process.argv[2].split('+');
  const page = css ? `out/_ds${process.pid}.html` : p;
  if (css) fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
  const t = await L.open(page, {viewport: {width: 1280, height: 720}});
  const Q = process.env.Q || 'min';
  if (Q !== 'hi') await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, Q);
  await t.p.mouse.move(640, 360); await t.p.waitForTimeout(2500);
  const {events} = await T.record(t.p, {browser: true, categories: 'cc,viz,gpu,skia,toplevel,disabled-by-default-viz.quads,disabled-by-default-cc.debug'},
    () => L.hold(t, 'ArrowUp', 1500, {delay: 0}));
  const ds = events.filter(e => e.ph === 'X' && e.name === 'Display::DrawAndSwap');
  const tot = {};
  for (const d of ds) for (const e of events)
    if (e.ph === 'X' && e.tid === d.tid && e.pid === d.pid && e.ts >= d.ts && e.ts + e.dur <= d.ts + d.dur && e !== d)
      tot[e.name] = (tot[e.name] || 0) + (e.tdur || e.dur) / 1000;
  const n = ds.length;
  console.log(`${process.argv[2]}: ${n} draws, ${(ds.reduce((s, e) => s + (e.tdur || e.dur) / 1000, 0) / n).toFixed(2)} ms each (thread)`);
  for (const [k, v] of Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, 18)) console.log('  ', (v / n).toFixed(2).padStart(7), k);
  await t.b.close();
  if (css) fs.unlinkSync(page);
})();
