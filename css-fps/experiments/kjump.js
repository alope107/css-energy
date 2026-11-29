// kjump.js: the portal window at one eye position with K forced to each value (harness only): screenshots
// out/kjump-<K>.png and the mean pixel difference of each against K=1, where the window is. A geometric mismatch shows
// as a large difference; resolution alone as a small one.
//   node experiments/kjump.js page.html [d] [Ks]
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
(async () => {
  const [src, d = '150', ks = '1,2,3,4,6'] = process.argv.slice(2);
  const html = fs.readFileSync(src, 'utf8').replace(/#INI\{--ix0:[^;]*;--iy0:[^;]*;--iz0:[^;]*/, `#INI{--ix0:250;--iy0:-22;--iz0:${-560 + +d}`);
  const shots = {};
  for (const K of ks.split(',')) {
    const page = path.join(path.dirname(src), '_kj.html');
    fs.writeFileSync(page, html.replace('</head>', `<style>.cam>.pt>.win{--K:${K}!important}.pt>.rip{display:none!important}</style></head>`));
    const t = await L.open(page, {viewport: {width: 1280, height: 720}});
    await t.p.mouse.move(640, 360); await t.p.waitForTimeout(2500);
    await t.p.evaluate(() => document.getAnimations().forEach(a => { if (/rim|flick/.test(a.animationName)) { a.pause(); a.currentTime = 0; } }));
    await t.p.waitForTimeout(200);
    const buf = await t.p.screenshot({path: `out/kjump-${K}.png`});
    shots[K] = await t.p.evaluate(async b64 => { const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
      const c = new OffscreenCanvas(im.width, im.height); const g = c.getContext('2d'); g.drawImage(im, 0, 0); return Array.from(g.getImageData(0, 0, im.width, im.height).data.filter((_, i) => i % 4 === 1)); }, buf.toString('base64'));
    await t.b.close(); fs.unlinkSync(page);
  }
  const base = shots[ks.split(',')[0]];
  for (const K of Object.keys(shots)) { let s = 0, n = 0; shots[K].forEach((v, i) => { const dv = Math.abs(v - base[i]); if (dv > 0) { s += dv; } n++; }); console.log('K', K, 'mean |diff| vs first', (s / n).toFixed(2)); }
})();
