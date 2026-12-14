// breakdown.js page.html [ms]: browser-wide trace totals by event name (top 22, ms per s) of an animating page (harness)
const B = require('../../../shared/js/browser.js').profile('physics');
const T = require('../../../shared/js/trace.js');
(async () => {
  const [page, ms = 2000] = process.argv.slice(2);
  const b = await B.launch(process.env.GPU ? {args: ['--no-sandbox', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--enable-features=Vulkan', '--use-vulkan=swiftshader']} : {});
  const p = await B.open(b, page, {viewport: {width: 1280, height: 720}});
  await p.waitForTimeout(1500);
  const {events} = await T.record(p, {browser: true, categories: 'cc,viz,gpu,skia,devtools.timeline,toplevel,disabled-by-default-skia,disabled-by-default-cc.debug'}, () => p.waitForTimeout(+ms));
  const tot = {}, cnt = {};
  for (const e of events) if (e.ph === 'X' && e.dur) { tot[e.name] = (tot[e.name] || 0) + e.dur / 1000; cnt[e.name] = (cnt[e.name] || 0) + 1; }
  Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, 22).forEach(([n, v]) => console.log(n.padEnd(55), (v / ms * 1000).toFixed(0).padStart(6), String(cnt[n]).padStart(6)));
  await b.close();
})();
