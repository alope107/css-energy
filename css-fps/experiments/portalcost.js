// portalcost.js page.html[+extra.css] ...: what the portals' views cost, per second, with both portals in view (the free
// corner: A on the wall ahead, B on the wall to the right): style (UpdateLayoutTree, thread time), the compositor's draw
// (Display::DrawAndSwap), raster (RasterTask), frames drawn, while idle (the rims turn), strafing left/right, and
// turning a little each way. Variants alternate ROUNDS times (interleaved, unleased) and print the median of each.
//   node experiments/portalcost.js out/riftlab.html out/riftlab.html+experiments/nowin.css
// INI=json: other start values (openAt names). VP=WxH viewport (default 1280x720).
const fs = require('fs');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
const INI = process.env.INI ? JSON.parse(process.env.INI) : {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400};
const [VW, VH] = (process.env.VP || '1280x720').split('x').map(Number);
const ROUNDS = +(process.env.ROUNDS || 3);
const ms = +(process.env.MS || 800);
// SWS=1: GPU compositing on SwiftShader (Chrome's GPU code path, on the CPU) instead of software compositing
const B = require('../../shared/js/browser.js').profile('physics');
let SB = null;
const sws = async () => (SB = SB || await B.launch({args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--enable-gpu-rasterization']}));
async function one(v, k) {
  const [p, ...css] = v.split('+');
  let page = p;
  if (css.length) { page = p.replace(/\.html$/, `._pc${k}.html`); fs.writeFileSync(page, fs.readFileSync(p, 'utf8').replace('</head>', `<style>${css.map(c => fs.existsSync(c) ? fs.readFileSync(c, 'utf8') : c).join('\n')}</style></head>`)); }
  const t = await L.openAt(page, INI, {viewport: {width: VW, height: VH}, ...(process.env.SWS ? {browser: await sws()} : {})});
  if (css.length) fs.unlinkSync(page);
  await L.ready(t);
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx, A.cy);
  await t.p.waitForTimeout(800);
  const runs = [['idle', () => t.p.waitForTimeout(ms)],
                ['strafe', async () => { await L.hold(t, 'ArrowLeft', ms / 2); await L.hold(t, 'ArrowRight', ms / 2); }],
                ['turn', async () => { await t.p.mouse.move(A.left + 3, A.cy); await t.p.waitForTimeout(ms / 4); await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(ms / 4);
                                       await t.p.mouse.move(A.left + A.u * t.info.consts.VW - 3, A.cy); await t.p.waitForTimeout(ms / 4); await t.p.mouse.move(A.cx, A.cy); await t.p.waitForTimeout(ms / 4); }]];
  const out = {};
  for (const [what, during] of runs) {
    const t0 = Date.now();
    const {events} = await T.record(t.p, {browser: true, categories: 'cc,viz,devtools.timeline,toplevel,disabled-by-default-devtools.timeline'}, during);
    const dt = (Date.now() - t0) / 1000;
    const X = n => events.filter(e => e.ph === 'X' && e.name === n);
    const tot = n => X(n).reduce((a, e) => a + (e.tdur !== undefined ? e.tdur : e.dur) / 1000, 0) / dt;
    const st = X('UpdateLayoutTree').map(e => (e.tdur !== undefined ? e.tdur : e.dur) / 1000);
    out[what] = {gpu: X('SkiaOutputSurfaceImplOnGpu::SwapBuffers').length + X('Graphics.Pipeline.DrawAndSwap').length, style: tot('UpdateLayoutTree'), pass: T.median(st), draw: tot('Display::DrawAndSwap'), raster: tot('RasterTask'),
                 paint: tot('Paint'), layer: tot('LayerTreeHostImpl::PrepareToDraw') , frames: X('Display::DrawAndSwap').length / dt};
  }
  await t.b.close();
  return out;
}
(async () => {
  const vs = process.argv.slice(2), res = vs.map(() => []);
  for (let r = 0; r < ROUNDS; r++) for (let i = 0; i < vs.length; i++) res[i].push(await one(vs[i], i));
  const med = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
  for (const what of ['idle', 'strafe', 'turn']) {
    console.log(`-- ${what} (per second; pass = median style ms per pass)`);
    for (let i = 0; i < vs.length; i++) {
      const g = k => med(res[i].map(o => o[what][k]));
      console.log(`  ${vs[i].slice(0, 60).padEnd(60)} style ${g('style').toFixed(0).padStart(4)} pass ${g('pass').toFixed(2).padStart(5)} draw ${g('draw').toFixed(0).padStart(4)} raster ${g('raster').toFixed(0).padStart(4)} paint ${g('paint').toFixed(0).padStart(3)} prep ${g('layer').toFixed(0).padStart(4)} fps ${g('frames').toFixed(0).padStart(3)} draw/frame ${(g('draw') / g('frames')).toFixed(1)}`);
    }
  }
  if (SB) await SB.close();
})();
