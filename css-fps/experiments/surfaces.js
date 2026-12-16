// surfaces.js page.html[+extra.css] ...: cc's render surface reasons (RenderSurfaceReasonCount) in a frame while
// strafing, portals in portalcost.js's corner: which parts of the copies make render surfaces.
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const INI = process.env.INI ? JSON.parse(process.env.INI) : {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
(async () => {
  for (const v of process.argv.slice(2)) {
    const [p, ...css] = v.split('+');
    let page = p;
    if (css.length) { page = p.replace(/\.html$/, '._sf.html'); fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${css.map(c => fs.existsSync(c) ? fs.readFileSync(c, 'utf8') : c).join('\n')}</style></head>`)); }
    const t = await L.openAt(page, INI, {viewport: {width: 1280, height: 720}});
    if (css.length) fs.unlinkSync(page);
    await L.ready(t);
    const {events} = await T.record(t.p, {browser: true, categories: 'cc'}, () => L.hold(t, 'ArrowLeft', 300));
    const r = events.filter(e => e.name === 'RenderSurfaceReasonCount').slice(-4).map(e => JSON.stringify(e.args));
    console.log(v.slice(0, 90).padEnd(90), [...new Set(r)].join(' '));
    await t.b.close();
  }
})();
