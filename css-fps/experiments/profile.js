// profile.js: browser-wide trace totals (ms per event name) over 1 s of ↑ walking, two variants side by side; SWS=1
//   for SwiftShader (harness only).   node experiments/profile.js a.html[+x.css] b.html[+y.css]
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const B = require('../../shared/js/browser.js').profile('physics');
const open = !process.env.SWS ? L.open : async (page, opts) => {
  const b = await B.launch({args: ['--no-sandbox', '--no-proxy-server', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
  const p = await B.open(b, page, {viewport: opts.viewport});
  return {b, p, cdp: await p.context().newCDPSession(p)};
};
(async () => {
  const out = {};
  for (const v of process.argv.slice(2)) {
    const [p, css] = v.split('+');
    const page = css ? 'out/_p.html' : p;
    if (css) fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
    const t = await open(page, {viewport: {width: 1280, height: 720}});
    await t.p.mouse.move(640, 360); await t.p.waitForTimeout(2500);
    const {events} = await T.record(t.p, {browser: true, categories: 'cc,viz,gpu,devtools.timeline,blink,toplevel,skia,disabled-by-default-skia.gpu'}, () => L.hold(t, 'ArrowUp', 1000, {delay: 0}));
    const tot = {};
    for (const e of events) if (e.ph === 'X' && e.dur) tot[e.name] = (tot[e.name] || 0) + e.dur / 1000;
    out[v] = tot;
    await t.b.close();
  }
  const [a, b] = Object.values(out);
  const names = Object.keys({...a, ...b}).sort((x, y) => Math.abs((b[y] || 0) - (a[y] || 0)) - Math.abs((b[x] || 0) - (a[x] || 0))).slice(0, 25);
  for (const n of names) console.log(n.padEnd(60), (a[n] || 0).toFixed(0).padStart(7), (b[n] || 0).toFixed(0).padStart(7));
})();
