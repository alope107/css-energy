// walkab.js: how far 1 s of ↑ walks (the whole pipeline's throughput: a slow frame rate walks less), pages
// interleaved round by round (harness only). Variants: page.html or page.html+extra.css (that CSS appended).
//   node experiments/walkab.js rounds a.html b.html+x.css ...
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const B = require('../../shared/js/browser.js').profile('physics');
// SWS=1: GPU compositing on SwiftShader instead of the physics profile's software compositing (--disable-gpu)
const open = !process.env.SWS ? L.open : async (page, opts) => {
  const b = await B.launch({args: ['--no-sandbox', '--no-proxy-server', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
  const p = await B.open(b, page, {viewport: opts.viewport});
  return {b, p, cdp: await p.context().newCDPSession(p)};
};
(async () => {
  const [rounds, ...vs] = process.argv.slice(2);
  const pages = vs.map((v, k) => {
    const [p, css] = v.split('+');
    if (!css) return p;
    const out = path.join(path.dirname(p), `_ab${k}.html`);
    fs.writeFileSync(out, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
    return out;
  });
  const res = vs.map(() => []);
  for (let r = 0; r < +rounds; r++) for (let k = 0; k < pages.length; k++) {
    const t = await open(pages[k], {viewport: {width: 1280, height: 720}});
    await t.p.mouse.move(640, 360);
    await t.p.waitForTimeout(2500);
    const a = await L.state(t.p, ['Z0']);
    await L.hold(t, 'ArrowUp', 1000, {delay: 0});     // (↑ walks; Space was the walk until the arrows took over)
    await t.p.waitForTimeout(300);
    const b = await L.state(t.p, ['Z0']);
    res[k].push(a.Z0 - b.Z0);
    await t.b.close();
  }
  const med = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
  vs.forEach((v, k) => console.log(v.padEnd(40), 'median', med(res[k]).toFixed(0), ' ', res[k].map(x => x.toFixed(0)).join(' ')));
  pages.forEach((p, k) => { if (p !== vs[k]) fs.unlinkSync(p); });
})();
