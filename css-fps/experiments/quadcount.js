// quadcount.js page.html[+extra.css] ...: SoftwareRenderer::DoDrawQuad per frame (count, ms) and render passes per frame,
// still (no input; idle with the rims turning) and strafing, portals in portalcost.js's corner.
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const INI = process.env.INI ? JSON.parse(process.env.INI) : {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
(async () => {
  for (const v of process.argv.slice(2)) {
    const [p, ...css] = v.split('+');
    let page = p;
    if (css.length) { page = p.replace(/\.html$/, '._qc.html'); fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${css.map(c => fs.existsSync(c) ? fs.readFileSync(c, 'utf8') : c).join('\n')}</style></head>`)); }
    const t = await L.openAt(page, INI, {viewport: {width: +(process.env.VW || 1280), height: +(process.env.VH || 720)}});
    if (css.length) fs.unlinkSync(page);
    await L.ready(t);
    const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(800);
    const {events} = await T.record(t.p, {browser: true, categories: 'viz,cc'}, async () => { await L.hold(t, 'ArrowLeft', 500); await L.hold(t, 'ArrowRight', 500); });
    const fr = events.filter(e => e.ph === 'X' && e.name === 'Display::DrawAndSwap').length;
    const q = events.filter(e => e.ph === 'X' && e.name === 'SoftwareRenderer::DoDrawQuad');
    const rp = events.filter(e => e.ph === 'X' && e.name === 'DirectRenderer::DrawRenderPass').length;
    const qms = q.reduce((a, e) => a + e.dur / 1000, 0);
    // the dearest quads by their args, if any
    console.log(`${v.slice(0, 70).padEnd(70)}: frames ${fr} quads/frame ${(q.length / fr).toFixed(0)} passes/frame ${(rp / fr).toFixed(1)} quad ms/frame ${(qms / fr).toFixed(1)}`);
    if (process.env.ARGS) console.log(JSON.stringify(q.slice(0, 3).map(e => e.args)));
    await t.b.close();
  }
})();
