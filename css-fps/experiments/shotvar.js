// shotvar.js out.png page.html[+extra.css]...: a screenshot per variant at portalcost.js's corner (INI= for others),
// after LOOK=dx (cursor offset in px from the middle) and WALK=ms of ArrowUp; prints the files.
const fs = require('fs');
const L = require('../tools/lib.js');
const INI = process.env.INI ? JSON.parse(process.env.INI) : {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
(async () => {
  const [out, ...vs] = process.argv.slice(2);
  for (const [k, v] of vs.entries()) {
    const [p, ...css] = v.split('+');
    let page = p;
    if (css.length) { page = p.replace(/\.html$/, `._sv${k}.html`); fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${css.map(c => fs.existsSync(c) ? fs.readFileSync(c, 'utf8') : c).join('\n')}</style></head>`)); }
    const t = await L.openAt(page, INI, {viewport: {width: 1280, height: 720}});
    if (css.length) fs.unlinkSync(page);
    await L.ready(t);
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx + (+process.env.LOOK || 0), A.cy + (+process.env.LOOKY || 0));
    if (process.env.WALK) await L.hold(t, process.env.KEY || 'ArrowUp', +process.env.WALK);
    await t.p.waitForTimeout(+(process.env.WAIT || 1200));
    const f = out.replace(/\.png$/, `.${k}.png`);
    await t.p.screenshot({path: f});
    console.log(f, v);
    await t.b.close();
  }
})();
