// flicker.js page.html [scenario,...] [runs]: walks through a portal pair placed by #INI, screencasting every frame,
// and saves the frames around the crossing to out/flicker/<scenario>-r<run>/ (NNN_<ms from the crossing>.jpg, plus
// cam.json: the camera per rAF). experiments/flicker.py then flags frames unlike both neighbours (a face missing for a
// frame). Scenarios (the lab is x, z ±560, floor y 0, y down in #INI): ww (back wall into right wall), wwo (the same,
// walked in at an angle), fw (floor into wall), wf (wall into floor), fc (floor under the player into ceiling), ff (dropped into a floor portal, out of a floor portal), dfw (dropped in, out of a wall), cor, corb (A on the back wall and B on the right wall, side by side in the corner: walked into A, into B; cord: run diagonally into the corner; ca1, ca2: into A at an angle towards the corner, out of B and on into A again; cb1, cb2: the same into B), wwb (ww walking backwards), wws (ww strafing in).
// HIDPI=1: 1280x720 at 2x. Run it with GPU=1 (SwiftShader GPU compositing, as Chrome with a GPU draws). Harness only.
const L = require('../tools/lib.js');
const fs = require('fs');
const S = {
  ww:  {ix0: 0, iz0: -300, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  wwo: {ix0: -150, iz0: -250, iYT: 0.45, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  fw:  {ix0: 0, iz0: -100, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  wf:  {ix0: 0, iz0: -300, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 1, iPBx: 250, iPBy: 0, iPBz: 250},
  wwb: {ix0: 0, iz0: -400, iYT: 3.14159, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0, key: 'ArrowDown'},
  wws: {ix0: 150, iz0: -470, iYT: 1.5708, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0, key: 'ArrowLeft'},
  ff:  {ix0: 0, iy0: -250, iz0: -250, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 1, iPBx: 300, iPBy: 0, iPBz: 250, key: null},
  dfw: {ix0: 0, iy0: -250, iz0: -250, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0, key: null},
  cor: {ix0: 480, iz0: -250, iYT: 0, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  corb: {ix0: 250, iz0: -480, iYT: 1.5708, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  cord: {ix0: 330, iz0: -330, iYT: 0.785, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  ca1: {ix0: 250, iz0: -250, iYT: 0.679, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  ca2: {ix0: 200, iz0: -400, iYT: 1.094, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  cb1: {ix0: 250, iz0: -250, iYT: 0.892, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  cb2: {ix0: 400, iz0: -200, iYT: 0.477, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  fc:  {ix0: 0, iy0: -250, iz0: 300, key: null, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: 300, iPBs: 2, iPBx: -200, iPBy: -320, iPBz: 0},
};
const names = (process.argv[3] || Object.keys(S).join(',')).split(','), RUNS = +(process.argv[4] || 2);
(async () => {
  const sh = L.shared();
  for (const name of names) for (let run = 0; run < RUNS; run++) {
    const dir = `out/flicker/${name}-r${run}`;
    fs.rmSync(dir, {recursive: true, force: true}); fs.mkdirSync(dir, {recursive: true});
    const page = process.env.HIDPI ? {viewport: {width: 1280, height: 720}, deviceScaleFactor: 2} : undefined;   // (HIDPI=1: a Mac's)
    const {key = 'ArrowUp', ...ini} = S[name];
    const t = await L.openAt(process.argv[2], ini, {browser: await sh.browser(), page});
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx, A.cy);
    await t.p.waitForTimeout(1500);
    await t.p.evaluate(() => { const cam = document.querySelector('.cam'); const t0 = performance.timeOrigin;
      const log = window.__c = []; const f = () => { if (window.__c !== log) return; const s = getComputedStyle(cam);
        const w = P => { const e = getComputedStyle(document.querySelector(`.cam>.p${P}>.win`)), pe = getComputedStyle(document.querySelector(`.cam>.p${P}`));
          return `${P} K${e.getPropertyValue('--K')} xn${(+e.getPropertyValue('--xn')).toFixed(1)} crop${e.getPropertyValue('--crop')} wof${e.getPropertyValue('--wof')} ebh${pe.getPropertyValue('--ebh')} ${(+e.getPropertyValue('--Ww')).toFixed(0)}x${(+e.getPropertyValue('--Wh')).toFixed(0)} ${e.visibility[0]}`; };
        log.push([t0 + performance.now(), ...['ex', 'ey', 'ez', 'vyt'].map(n => +s.getPropertyValue('--' + n)), w('A') + ' | ' + w('B')]); requestAnimationFrame(f); }; requestAnimationFrame(f); });
    const frames = [];
    t.cdp.on('Page.screencastFrame', fr => { frames.push(fr); t.cdp.send('Page.screencastFrameAck', {sessionId: fr.sessionId}).catch(() => {}); });
    await t.cdp.send('Page.startScreencast', {format: 'jpeg', quality: 80, everyNthFrame: 1});
    const ctl = {}; const walk = key ? L.hold(t, key, 20000, {ctl, rate: 10}) : null;
    let jumped = 0;
    for (let k = 0; k < 400; k++) {
      await t.p.waitForTimeout(40);
      const lg = await t.p.evaluate(() => window.__c.slice(-2));
      if (!jumped && lg.length === 2 && Math.hypot(lg[1][1] - lg[0][1], lg[1][2] - lg[0][2], lg[1][3] - lg[0][3]) > 60) jumped = Date.now();
      if (jumped && Date.now() - jumped > +(process.env.TAIL || 900)) break;
    }
    ctl.stop = true; if (walk) await walk;
    await t.cdp.send('Page.stopScreencast');
    const log = await t.p.evaluate(() => { const l = window.__c; window.__c = null; return l; });
    const ix = log.findIndex((r, i) => i && Math.hypot(r[1] - log[i - 1][1], r[2] - log[i - 1][2], r[3] - log[i - 1][3]) > 60);
    const tc = ix > 0 ? log[ix][0] : null;
    let n = 0;
    frames.forEach((fr, i) => { const dt = tc === null ? 0 : fr.metadata.timestamp * 1000 - tc;
      if (tc === null || (dt > -700 && dt < +(process.env.TAIL || 900))) { fs.writeFileSync(`${dir}/${String(i).padStart(4, '0')}_${dt.toFixed(0)}.jpg`, Buffer.from(fr.data, 'base64')); n++; } });
    fs.writeFileSync(`${dir}/cam.json`, JSON.stringify({tc, log}));
    if (process.env.ROWS && ix > 0) for (const q of log.slice(Math.max(0, ix - +process.env.ROWS), ix + +process.env.ROWS))
      console.log('  ', (q[0] - tc).toFixed(0).padStart(5), q.slice(1, 5).map(v => v.toFixed(1)).join(' '), q[5]);
    console.log(`${name} r${run}: ${frames.length} frames, ${n} saved, ${tc ? 'crossed' : 'NEVER CROSSED'}`);
    await t.b.close();
  }
  await sh.close();
})();
