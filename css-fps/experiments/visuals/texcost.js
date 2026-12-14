// texcost.js page.html: facing the +x wall's monitors (props.py "animated textures"), idle then strafing: frames drawn,
// raster, paint, style, compositor draw prep and viz draw (ms per s), plus whether each screen changes between two
// shots 0.3 s apart (CHECK=1). GPU=1: GPU compositing on SwiftShader's Vulkan. Harness only.
const L = require('../../tools/lib.js');
const T = require('../../../shared/js/trace.js');
const B = require('../../../shared/js/browser.js').profile('physics');
const GPUARGS = ['--no-sandbox', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--enable-features=Vulkan', '--use-vulkan=swiftshader'];
(async () => {
  const page = process.argv[2];
  const fs = require('fs'), path = require('path');
  const html = fs.readFileSync(page, 'utf8').replace(/#INI\{[^}]*\}/, s => s.replace(/--ix0:[^;}]*/, '--ix0:200').replace(/--iz0:[^;}]*/, '--iz0:40').replace(/--iYT:[^;}]*/, `--iYT:${Math.PI / 2}`));
  const tmp = path.join(path.dirname(page), `_tc${process.pid}.html`); fs.writeFileSync(tmp, html);
  const b = await B.launch(process.env.GPU ? {args: GPUARGS} : {});
  const p = await B.open(b, tmp, {viewport: {width: 1280, height: 720}});
  const t = {b, p, cdp: await p.context().newCDPSession(p)};
  await p.mouse.move(640, 360); await p.waitForTimeout(2500);
  if (process.env.CHECK) {
    const v = await p.evaluate(() => [...document.querySelectorAll('.cam video')].map(v => `${v.paused ? 'paused' : 'playing'} t=${v.currentTime.toFixed(2)} ready=${v.readyState}`));
    console.log('videos', JSON.stringify(v));
    const a = await p.screenshot(); await p.waitForTimeout(300); const c = await p.screenshot();
    const {PNG} = (() => { try { return require('pngjs'); } catch (e) { return {}; } })();
    console.log('frames differ:', !a.equals(c));
  }
  const out = [];
  for (const [what, during] of [['idle', () => p.waitForTimeout(1500)], ['strafe', () => L.hold(t, 'ArrowLeft', 1500, {delay: 0})]]) {
    const {events} = await T.record(p, {browser: true, categories: 'cc,viz,devtools.timeline,toplevel,disabled-by-default-devtools.timeline,media'}, during);
    const tot = n => events.filter(e => e.ph === 'X' && e.name === n).reduce((a, e) => a + e.dur / 1000, 0) / 1.5;
    const fr = events.filter(e => e.ph === 'X' && e.name === 'Display::DrawAndSwap').length / 1.5;
    out.push(`${what} fps ${fr.toFixed(0)} raster ${tot('RasterTask').toFixed(0)} paint ${tot('Paint').toFixed(0)} style ${tot('UpdateLayoutTree').toFixed(0)} prep ${tot('ProxyImpl::ScheduledActionDraw').toFixed(0)} draw ${tot('Display::DrawAndSwap').toFixed(0)}`);
  }
  console.log(out.join(' | '));
  await b.close(); fs.unlinkSync(tmp);
})();
