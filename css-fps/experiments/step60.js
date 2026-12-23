// step60.js page.html scenario[,scenario...] [ms=1400]: a portal crossing at an exact 60 fps, however slow the machine
// (../../shared/js/exactframes.js: begin-frame control and virtual time) while the up arrow is held, every frame from
// 250 ms before the crossing to 500 after saved to out/step/<scenario>/NNN.jpg, with the camera per frame in cam.json. A
// screencast skips frames on a slow machine; this doesn't. Then experiments/flicker.py out/step/*.
// SHELL_BIN=/path/chrome-headless-shell; YAW=rad, DX=, DZ=: turn and shift the start; HZ=60; SIZE=960x540; Q=hi|med|lo|min;
// DPR=2; FMT=png; TAG=: a suffix for the folder; HITCH=ms: a frame that much late just before the crossing. MAC=1: what a Mac's
// Chrome does and Linux's doesn't (Graphite, undamaged render passes not drawn again). Chrome waits for all raster before
// each frame here, so a late tile never shows: what's wrong in these frames is the page's geometry or state, or the
// compositor's drawing. GPU compositing on SwiftShader. Two runs give the same frames, byte for byte: compare folders.
// (Until 2026-12-23 the frame clock ran behind Chrome's own and the page's time was the real one, 17 to 83 ms a frame, so
// the frames before that weren't "exact 60 fps". Each frame's page time is checked now.) Harness only.
const fs = require('fs'), path = require('path'), X = require('../../shared/js/exactframes.js');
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
const E = process.env, [width, height] = (E.SIZE || '960x540').split('x').map(Number), FMT = E.FMT || 'jpeg';
(async () => {
  const [page, names, MS = 1400] = process.argv.slice(2); let bad = 0;
  for (const name of names.split(',')) {
    const ini = {...S[name]}; if (E.YAW) ini.iYT += +E.YAW; if (E.DX) ini.ix0 += +E.DX; if (E.DZ) ini.iz0 += +E.DZ;
    const html = fs.readFileSync(page, 'utf8').replace(/#INI\{[^}]*\}/, x => Object.entries(ini).reduce((s, [k, v]) => { const r = new RegExp(`--${k}:[^;}]*`); if (!r.test(s)) throw new Error('no --' + k); return s.replace(r, `--${k}:${v}`); }, x));
    const tmp = path.resolve(path.dirname(page), `_st${process.pid}.html`); fs.writeFileSync(tmp, html);
    const t = await X.open(tmp, {width, height, dpr: +(E.DPR || 1), mac: !!E.MAC, hz: +(E.HZ || 60), args: (E.GPU_ARGS || '').split(' ').filter(Boolean)}).finally(() => fs.unlinkSync(tmp));
    try {
      if (E.Q) await t.js(`document.getElementById('q${E.Q}').checked=true`);
      t.mouse(width / 2, height / 2); await t.frames(90);
      const st = `(()=>{const c=getComputedStyle(document.querySelector('.cam')),g=n=>+c.getPropertyValue('--'+n);const w=P=>{const e=getComputedStyle(document.querySelector('.cam>.p'+P+'>.win'));return P+' K'+e.getPropertyValue('--K')+' xn'+(+e.getPropertyValue('--xn')).toFixed(1)+' wof'+e.getPropertyValue('--wof')};return [g('ex'),g('ey'),g('ez'),g('vyt'),g('cpt'),w('A')+' | '+w('B'),document.timeline.currentTime]})()`;
      t.key('ArrowUp'); const log = [], shots = [], at = []; let cross = -1, late = 0, i0 = await t.js(st), rep = 0;
      for (let i = 0; i < MS / t.dt; i++) {
        if (i * t.dt > 500 && i * t.dt - rep >= 33) { t.key('ArrowUp', 'repeat'); rep = i * t.dt; }      // (the key's own repeat, after its delay)
        const l = log[i - 1], dt = E.HITCH && !late && l && Math.hypot(l[0] - ini.iPAx, l[2] - ini.iPAz) < +(E.NEAR || 40) ? (late = +E.HITCH) : t.dt;
        const r = await t.frame({dt, shot: FMT}); at.push(dt); shots.push(r.data); log.push(await t.js(st));
        const b = log[i]; if (cross < 0 && l && Math.hypot(b[0] - l[0], b[1] - l[1], b[2] - l[2]) > 40) cross = i;
        if (cross >= 0 && (i - cross) * t.dt > 500) break;
      }
      const off = Math.max(...log.map((l, i) => Math.abs(l[6] - (i ? log[i - 1] : i0)[6] - at[i]))); if (off > 0.2) bad++;
      const dir = `out/step/${name}${E.TAG || ''}`; fs.rmSync(dir, {recursive: true, force: true}); fs.mkdirSync(dir, {recursive: true});
      const from = Math.max(0, cross < 0 ? 0 : cross - Math.round(250 / t.dt)); let n = 0;
      shots.forEach((s, i) => { if (i >= from && s) { fs.writeFileSync(`${dir}/${String(i).padStart(3, '0')}.${FMT === 'jpeg' ? 'jpg' : FMT}`, s); n++; } });
      fs.writeFileSync(`${dir}/cam.json`, JSON.stringify({cross, log}));
      console.log(`${name}: ${cross < 0 ? 'NEVER CROSSED, last ' + JSON.stringify(log.at(-1)) : 'crossed at frame ' + cross}, ${n} frames, ${shots.filter(s => !s).length} without damage` +
        (off > 0.2 ? `; THE CLOCK ISN'T EXACT: a frame's page time was ${off.toFixed(1)} ms off its own` : `, each ${t.dt.toFixed(1)} ms of page time`));
    } finally { await t.close(); }
  }
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
