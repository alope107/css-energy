// drawprof.js page.html[+extra.css] ...: browser-wide trace totals by event name (ms per second) while strafing with both
// portals in view (portalcost.js's corner), variants side by side: where the compositor's time goes.
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const INI = process.env.INI ? JSON.parse(process.env.INI) : {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
(async () => {
  const out = {};
  for (const v of process.argv.slice(2)) {
    const [p, css] = v.split('+');
    let page = p;
    if (css) { page = p.replace(/\.html$/, '._dp.html'); fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`)); }
    const t = await L.openAt(page, INI, {viewport: {width: 1280, height: 720}});
    if (css) fs.unlinkSync(page);
    await L.ready(t);
    const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(800);
    const t0 = Date.now();
    const {events} = await T.record(t.p, {browser: true, categories: process.env.CATS || 'cc,viz,gpu,devtools.timeline,blink,toplevel,skia,disabled-by-default-viz.quads'},
      async () => { await L.hold(t, 'ArrowLeft', 500); await L.hold(t, 'ArrowRight', 500); });
    const dt = (Date.now() - t0) / 1000;
    const tot = {};
    for (const e of events) if (e.ph === 'X' && e.dur) tot[e.name] = (tot[e.name] || 0) + e.dur / 1000 / dt;
    tot['#frames'] = events.filter(e => e.name === 'Display::DrawAndSwap').length / dt;
    out[v] = tot;
    await t.b.close();
  }
  const cols = Object.values(out);
  const names = Object.keys(Object.assign({}, ...cols)).sort((x, y) => Math.max(...cols.map(c => c[y] || 0)) - Math.max(...cols.map(c => c[x] || 0))).slice(0, +(process.env.TOP || 40));
  for (const n of names) console.log(n.slice(0, 60).padEnd(60), cols.map(c => (c[n] || 0).toFixed(0).padStart(7)).join(''));
})();
