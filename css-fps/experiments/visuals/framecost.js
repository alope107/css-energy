// framecost.js page.html [ms]: frames drawn, raster, draw, style and paint (ms per s) over ms of an already-animating
// page (harness only; software compositing, the physics profile). Prints one line: fps N raster N draw N style N paint N.
const B = require('../../../shared/js/browser.js').profile('physics');
const T = require('../../../shared/js/trace.js');
(async () => {
  const [page, ms = 2000] = process.argv.slice(2);
  const b = await B.launch(process.env.GPU ? {args: ['--no-sandbox', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--enable-features=Vulkan', '--use-vulkan=swiftshader']} : {});
  const p = await B.open(b, page, {viewport: {width: +(process.env.W || 1280), height: +(process.env.H || 720)}});
  await p.waitForTimeout(1500);
  const {events} = await T.record(p, {browser: true, categories: 'cc,viz,devtools.timeline,toplevel,disabled-by-default-devtools.timeline'}, () => p.waitForTimeout(+ms));
  const tot = n => events.filter(e => e.ph === 'X' && e.name === n).reduce((a, e) => a + e.dur / 1000, 0) / ms * 1000;
  const frames = events.filter(e => e.ph === 'X' && e.name === 'Display::DrawAndSwap').length / ms * 1000;
  console.log(`fps ${frames.toFixed(1)} raster ${tot('RasterTask').toFixed(0)} draw ${tot('Display::DrawAndSwap').toFixed(0)} style ${tot('UpdateLayoutTree').toFixed(0)} paint ${tot('Paint').toFixed(0)} layerize ${tot('UpdateLayers').toFixed(0)}`);
  await b.close();
})();
