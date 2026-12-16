// cropcheck.js: the window cut to the screen against the whole window, in one page at one moment and the same forced
// K, so only the cut differs (harness only): out/crop-<d>-cut.png / -whole.png and the mean pixel difference.
//   node experiments/cropcheck.js page.html [d,d,...] [K]
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const grab = async (t, file) => {
  const buf = await t.p.screenshot({path: file});
  return t.p.evaluate(async b64 => { const im = new Image(); im.src = 'data:image/png;base64,' + b64; await im.decode();
    const c = new OffscreenCanvas(im.width, im.height); const g = c.getContext('2d'); g.drawImage(im, 0, 0); return Array.from(g.getImageData(0, 0, im.width, im.height).data.filter((_, i) => i % 4 === 1)); }, buf.toString('base64'));
};
(async () => {
  const [src, ds = '40,20,10', K = '8'] = process.argv.slice(2);
  for (const d of ds.split(',')) {
    const page = path.join(path.dirname(src), '_cc.html');
    fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{--ix0:[^;]*;--iy0:[^;]*;--iz0:[^;]*/, `#INI{--ix0:250;--iy0:-22;--iz0:${-560 + +d}`)
      .replace('</head>', `<style>.cam>.pt>.win{--K:${K}!important}.pt>.rip{display:none!important}.whole .cam>.pt>.win{--whit:0!important;--wmix:0!important}.clipw .cam>.pt>.win{--whit:0!important;--wmix:0!important;--crop:1!important}</style></head>`));
    const t = await L.open(page, {viewport: {width: 1280, height: 720}});
    await t.p.mouse.move(640, 360); await t.p.waitForTimeout(1500);
    // freeze the page: every animation paused (the registers' timelines too, so nothing moves between the shots)
    await t.p.evaluate(() => document.getAnimations().forEach(a => { try { if (/^(rip|popen|pgrow)/.test(a.animationName)) a.finish(); else a.pause(); } catch (e) {} }));
    await t.p.waitForTimeout(300);
    const st = () => t.p.evaluate(() => { const s = getComputedStyle(document.querySelector('.cam>.pB>.win')); return ['--crop', '--wx0', '--wx1', '--wy0', '--wy1', '--xn', '--xt', '--xb'].map(n => n + '=' + parseFloat(s.getPropertyValue(n)).toFixed(1)).join(' '); });
    const a = await grab(t, `out/crop-${d}-cut.png`); console.log(d, 'cut  ', await st());
    await t.p.evaluate(() => document.body.classList.add('whole')); await t.p.waitForTimeout(300);
    const b = await grab(t, `out/crop-${d}-whole.png`); console.log(d, 'whole', await st());
    await t.p.evaluate(() => { document.body.classList.remove('whole'); document.body.classList.add('clipw'); }); await t.p.waitForTimeout(300);
    const c = await grab(t, `out/crop-${d}-clipw.png`); console.log(d, 'clipw', await st());
    const md = (x, y) => { let s = 0; x.forEach((v, i) => { s += Math.abs(v - y[i]); }); return (s / x.length).toFixed(2); };
    console.log(d, 'mean |cut - whole|', md(a, b), '|clipw - whole|', md(c, b), '|cut - clipw|', md(a, c));
    await t.b.close(); fs.unlinkSync(page);
  }
})();
