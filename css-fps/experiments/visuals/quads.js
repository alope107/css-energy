// quads.js page.html [GPU=1]: per drawn frame while ↑ walks 1 s: quads drawn, frames, and the compositor's draw prep
// (harness only). Software: SoftwareRenderer::DoDrawQuad; GPU: drawEdgeAAQuad.
const L = require('../../tools/lib.js');
const T = require('../../../shared/js/trace.js');
const B = require('../../../shared/js/browser.js').profile('physics');
const GPUARGS = ['--no-sandbox', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--enable-features=Vulkan', '--use-vulkan=swiftshader'];
(async () => {
  let page = process.argv[2];
  // XCSS='rules': appended to the page (an ablation), from a temporary copy
  if (process.env.XCSS) { const fs = require('fs'); const tmp = page.replace(/\.html$/, `_x${process.pid}.html`);
    fs.writeFileSync(tmp, fs.readFileSync(page, 'utf8').replace('</head>', `<style>${process.env.XCSS}</style></head>`)); page = tmp; process.on('exit', () => fs.unlinkSync(tmp)); }
  let t;
  if (process.env.GPU) { const b = await B.launch({args: GPUARGS}); const p = await B.open(b, page, {viewport: {width: 1280, height: 720}}); t = {b, p, cdp: await p.context().newCDPSession(p)}; }
  else t = await L.open(page, {viewport: {width: 1280, height: 720}});
  await t.p.mouse.move(640, 360); await t.p.waitForTimeout(2500);
  const walk = !process.env.IDLE;
  const {events} = await T.record(t.p, {browser: true, categories: 'cc,viz,skia,disabled-by-default-skia,devtools.timeline,toplevel'}, () => walk ? L.hold(t, 'ArrowUp', 1000, {delay: 0}) : t.p.waitForTimeout(1000));
  const c = n => events.filter(e => e.ph === 'X' && e.name.includes(n)).length;
  const d = n => events.filter(e => e.ph === 'X' && e.name === n).reduce((a, e) => a + e.dur / 1000, 0);
  const fr = c('Display::DrawAndSwap');
  console.log(`frames ${fr} quads/frame ${((c('DoDrawQuad') + c('drawEdgeAAQuad')) / fr).toFixed(0)} prep ${(d('ProxyImpl::ScheduledActionDraw') / fr).toFixed(2)} ms/frame calcRP ${(d('LayerTreeHostImpl::CalculateRenderPasses') / fr).toFixed(2)} updLayers ${(d('LayerTreeHost::DoUpdateLayers') / fr).toFixed(2)}`);
  if (process.env.TOP) { const tot = {}; for (const e of events) if (e.ph === 'X' && e.dur) tot[e.name] = (tot[e.name] || 0) + e.dur / 1000;
    Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, +process.env.TOP).forEach(([n, v]) => console.log('  ' + n.slice(0, 70).padEnd(70), (v / fr).toFixed(2))); }
  await t.b.close();
})();
// (TOP=n: also the n costliest event names, ms per frame)
