// step60.js page.html scenario[,scenario...] [ms=1400]: a portal crossing at an exact 60 fps, however slow the machine
// (../../shared/js/pump.js: the harness issues the frames) while the up arrow is held, every frame from 250 ms before the
// crossing to 500 after drawn and saved to out/step/<scenario>/NNN.jpg, with the camera per frame in cam.json. A screencast
// skips frames on a slow machine; this doesn't. Then experiments/flicker.py out/step/*.
// SHELL_BIN=/path/chrome-headless-shell; YAW=rad, DX=, DZ=: turn and shift the start; HZ=60 (or `uneven`: frames as a loaded
// machine draws them, 1/60 to 1/10 s); SIZE=960x540; Q=hi|med|lo|min; DPR=2; FMT=png; TAG=: a suffix for the folder; HITCH=ms: one
// frame that long just before the crossing. MAC=1: what a Mac's Chrome does and Linux's doesn't (Skia Graphite, and undamaged
// render passes not drawn again); GPU_ARGS=: more flags. Two runs give the same frames: compare folders. Chrome waits for all
// raster before each frame here, so a late tile never shows (tools/blank.js looks for those): what's wrong in these frames
// is the page's geometry or state, or how the compositor draws them. GPU compositing on SwiftShader.
// (Until 2026-12-23 its frame times ran behind Chrome's own clock and the page's time was the real one, 17 to 83 ms a frame:
// "clean at an exact 60 fps" from before that was never at 60 fps. Each frame's page time is checked now.) Harness only.
const fs = require('fs'), path = require('path'), P = require('../../shared/js/pump.js');
const C = {iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480};
const W = {iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0};
const S = {
  ww: {ix0: 0, iz0: -440, iYT: 0, ...W}, wwo: {ix0: -60, iz0: -440, iYT: 0.45, ...W}, wwp: {ix0: 60, iz0: -440, iYT: -0.45, ...W},
  wwq: {ix0: -110, iz0: -460, iYT: 0.85, ...W}, wwr: {ix0: 110, iz0: -460, iYT: -0.85, ...W},
  opp: {ix0: 0, iz0: -440, iYT: 0, ...W, iPBs: 6, iPBx: 0, iPBz: 560}, same: {ix0: 0, iz0: -440, iYT: 0.3, ...W, iPBs: 5, iPBx: 250, iPBz: -560},
  fw: {ix0: 0, iz0: -130, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  wf: {ix0: 0, iz0: -440, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 1, iPBx: 250, iPBy: 0, iPBz: 250},
  wc: {ix0: 0, iz0: -440, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 2, iPBx: 250, iPBy: -440, iPBz: 250},
  cor: {ix0: 480, iz0: -440, iYT: 0, ...C}, ca1: {ix0: 390, iz0: -450, iYT: 0.68, ...C}, cb1: {ix0: 450, iz0: -390, iYT: 0.89, ...C},
};
const E = process.env, [width, height] = (E.SIZE || '960x540').split('x').map(Number), FMT = E.FMT || 'jpeg', HZ = E.HZ === 'uneven' ? E.HZ : +(E.HZ || 60);
const MAC = ['--enable-skia-graphite', '--skia-graphite-dawn-backend=swiftshader', '--enable-features=AllowUndamagedNonrootRenderPassToSkip'];
(async () => {
  const [page, names, MS = 1400] = process.argv.slice(2); let bad = 0;
  const b = await P.launch({extraArgs: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', ...(E.DPR ? [`--force-device-scale-factor=${E.DPR}`] : []), ...(E.MAC ? MAC : []), ...(E.GPU_ARGS || '').split(' ').filter(Boolean)]});
  for (const name of names.split(',')) {
    const ini = {...S[name]}; if (E.YAW) ini.iYT += +E.YAW; if (E.DX) ini.ix0 += +E.DX; if (E.DZ) ini.iz0 += +E.DZ;
    const html = fs.readFileSync(page, 'utf8').replace(/#INI\{[^}]*\}/, x => Object.entries(ini).reduce((s, [k, v]) => { const r = new RegExp(`--${k}:[^;}]*`); if (!r.test(s)) throw new Error('no --' + k); return s.replace(r, `--${k}:${v}`); }, x));
    const tmp = path.resolve(path.dirname(page), `_st${process.pid}.html`); fs.writeFileSync(tmp, html);
    const p = await b.newPage({viewport: {width, height}, deviceScaleFactor: +(E.DPR || 1), fps: HZ});
    await p.goto('file://' + tmp).finally(() => fs.unlinkSync(tmp));
    if (E.Q) await p.evaluate(q => { document.getElementById('q' + q).checked = true; }, E.Q);
    p.pump.drawNext = true; await p.pump.frames(90);      // (the first one drawn: in Chrome 159 the first drawn frame after 90 that weren't never ended)
    const cam = () => p.evaluate(() => { const c = getComputedStyle(document.querySelector('.cam')), g = n => +c.getPropertyValue('--' + n);
      const w = P => { const e = getComputedStyle(document.querySelector('.cam>.p' + P + '>.win')); return P + ' K' + e.getPropertyValue('--K') + ' xn' + (+e.getPropertyValue('--xn')).toFixed(1) + ' wof' + e.getPropertyValue('--wof'); };
      return [g('ex'), g('ey'), g('ez'), g('vyt'), g('cpt'), w('A') + ' | ' + w('B'), document.timeline.currentTime]; });
    await p.keyboard.down('ArrowUp'); const log = [], shots = [], at = [], t0 = p.now(); let cross = -1, late = 0, was = await cam(), rep = 0, seen = 0;
    while (p.now() - t0 < +MS) {
      if (p.now() - t0 > 500 && p.now() - rep >= 33) { await p.keyboard.down('ArrowUp'); rep = p.now(); }      // (the key's own repeat, after its delay)
      const l = log[log.length - 1], before = p.now(); if (E.HITCH && !late && l && Math.hypot(l[0] - ini.iPAx, l[2] - ini.iPAz) < +(E.NEAR || 40)) { late = 1; p.pump.fps = 1000 / +E.HITCH; }
      shots.push(await p.screenshot({type: FMT, quality: FMT === 'jpeg' ? 85 : undefined})); p.pump.fps = HZ; at.push(p.now() - before);      // (the one frame that passes)
      const c = await cam(); log.push(c); if (cross < 0 && l && Math.hypot(c[0] - l[0], c[1] - l[1], c[2] - l[2]) > 40) { cross = log.length - 1; seen = p.now(); }
      if (cross >= 0 && p.now() - seen > 500) break;
    }
    const off = Math.max(...log.map((l, i) => Math.abs(l[6] - (i ? log[i - 1] : was)[6] - at[i]))); if (off > 0.2) bad++;
    const dir = `out/step/${name}${E.TAG || ''}`; fs.rmSync(dir, {recursive: true, force: true}); fs.mkdirSync(dir, {recursive: true}); let n = 0, start = cross < 0 ? 0 : cross;
    for (let ms = 0; start > 0 && cross >= 0 && ms < 250; start--) ms += at[start - 1];
    shots.forEach((s, i) => { if (i >= start && s.length) { fs.writeFileSync(`${dir}/${String(i).padStart(3, '0')}.${FMT === 'jpeg' ? 'jpg' : FMT}`, s); n++; } });
    fs.writeFileSync(`${dir}/cam.json`, JSON.stringify({cross, log, at, ini}));
    console.log(`${name}: ${cross < 0 ? 'NEVER CROSSED, last ' + JSON.stringify(log.at(-1)) : 'crossed at frame ' + cross}, ${n} frames, ${shots.filter(s => !s.length).length} without damage` +
      (off > 0.2 ? `; THE CLOCK ISN'T EXACT: a frame's page time was ${off.toFixed(1)} ms off its own` : `, page time ${Math.min(...at).toFixed(1)} to ${Math.max(...at).toFixed(1)} ms a frame, exact`));
    await p.close();
  }
  await b.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
