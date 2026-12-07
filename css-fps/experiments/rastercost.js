// rastercost.js page.html[+extra.css] [ms]: raster worker time (RasterTask, ms per second) and the compositor's draw
// (DrawAndSwap) while idle, walking (up arrow) and turning (cursor in the right turn zone): which motions re-raster.
// The faces' paint (textures, gradients) is rastered on worker threads; a face that re-rasters every frame of a walk
// costs more than any style work. Harness only.
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const [p, css] = process.argv[2].split('+');
  const page = css ? 'out/_rc.html' : p;
  if (css) fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${fs.readFileSync(css, 'utf8')}</style></head>`));
  const ms = +(process.argv[3] || 1500);
  const t = await L.open(page, {viewport: {width: 1280, height: 720}});
  if (process.env.Q) await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, process.env.Q);     // (Q=min|lo|med|hi: a quality preset)
  await t.p.mouse.move(640, 360); await t.p.waitForTimeout(2500);
  const A = await L.arena(t);
  const runs = [['idle', () => t.p.waitForTimeout(ms)], ['walk', () => L.hold(t, 'ArrowUp', ms, {delay: 0})],
                ['turn', async () => { await t.p.mouse.move(A.cx + (t.info.consts.VW / 2 - 30) * A.u, A.cy); await t.p.waitForTimeout(ms); await t.p.mouse.move(A.cx, A.cy); }]];
  const out = [];
  for (const [what, during] of runs) {
    const {events} = await T.record(t.p, {browser: true, categories: 'cc,viz,devtools.timeline,toplevel,disabled-by-default-devtools.timeline'}, during);
    const tot = n => events.filter(e => e.ph === 'X' && e.name === n).reduce((a, e) => a + e.dur / 1000, 0) / ms * 1000;
    out.push(`${what} raster ${tot('RasterTask').toFixed(0)} draw ${tot('Display::DrawAndSwap').toFixed(0)} style ${tot('UpdateLayoutTree').toFixed(0)} paint ${tot('Paint').toFixed(0)}`);
  }
  console.log(out.join(' | '), '(ms per s)');
  console.log(`walkraster ${out[1].match(/raster (\d+)/)[1]} walkdraw ${out[1].match(/draw (\d+)/)[1]}`);
  await t.b.close();
  if (css) fs.unlinkSync(page);
})();
