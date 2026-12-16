// flash.js page.html [runs]: walks into wall portal A (out of B) RUNS times, screencasting every frame, and flags a
// frame whose luminance jumps against both neighbours or that is >2% black (saved to out/cast2/). POLL=1 prints the
// camera and both windows' state (K xn xt xb wx0 wx1 wy0 wy1 crop whit) polled around it, LOG=1 per rAF (that log
// changes the timing: the big flash didn't show with it); TAIL=ms after leaving B (700). Harness only.
const L = require('./lib.js');
const fs = require('fs');
const RUNS = +(process.argv[3] || 3);
async function lum(p, fr) {
  return p.evaluate(async d => { const im = new Image(); im.src = d; await im.decode();
    const c = new OffscreenCanvas(im.width, im.height), x = c.getContext('2d'); x.drawImage(im, 0, 0);
    const px = x.getImageData(0, 0, im.width, Math.floor(im.height * 0.85)).data; let s = 0, blk = 0;
    for (let i = 0; i < px.length; i += 16) { const l = (px[i] + px[i + 1] + px[i + 2]) / 3; s += l; if (l < 12) blk++; }
    return [s / (px.length / 16), blk / (px.length / 16)]; }, 'data:image/jpeg;base64,' + fr.data);
}
(async () => {
  fs.mkdirSync('out/cast2', {recursive: true});
  for (let run = 0; run < RUNS; run++) {
    const t = await L.openAt(process.argv[2], L.TWO);     // (the game starts with no portals since 2026-12-16: the lab's old pair)
    await t.p.waitForTimeout(1800);
    const s = await L.state(t.p, ['PAx', 'PAz']);
    await L.face(t, [s.PAx, -40, s.PAz]);
    if (process.env.LOG === '1') await t.p.evaluate(() => {
      const g = sel => { const e = document.querySelector(sel); return e ? getComputedStyle(e) : null; };
      const cam = g('.cam'), wa = g('.cam>.pA>.win'), wb = g('.cam>.pB>.win'), pa = g('.cam>.pA'), pb = g('.cam>.pB');
      const W = ['K', 'xn', 'xt', 'xb', 'wx0', 'wx1', 'wy0', 'wy1', 'crop', 'whit'];
      const log = window.__log = [];
      const f = () => { if (window.__log !== log) return;
        const r = {t: performance.timeOrigin + performance.now()};
        for (const n of ['ex', 'ey', 'ez', 'vyt']) r[n] = +cam.getPropertyValue('--' + n);
        for (const [k, w] of [['A', wa], ['B', wb]]) { r[k] = W.map(n => +(+w.getPropertyValue('--' + n)).toFixed(2)).join(' '); r[k + 'v'] = w.visibility + '/' + w.display; }
        r.ebh = pa.getPropertyValue('--ebh') + pb.getPropertyValue('--ebh');
        log.push(r); requestAnimationFrame(f); };
      requestAnimationFrame(f);
    });
    const frames = [];
    t.cdp.on('Page.screencastFrame', f => { frames.push(f); t.cdp.send('Page.screencastFrameAck', {sessionId: f.sessionId}).catch(() => {}); });
    const ctl = {}, walk = L.hold(t, 'ArrowUp', 30000, {ctl});
    let started = false;
    const poll = [];
    const snap = () => t.p.evaluate(() => { const c = getComputedStyle(document.querySelector('.cam')), w = getComputedStyle(document.querySelector('.cam>.pA>.win')), w2 = getComputedStyle(document.querySelector('.cam>.pB>.win'));
      const W = ['K', 'xn', 'xt', 'xb', 'wx0', 'wx1', 'wy0', 'wy1', 'crop', 'whit'];
      return {t: performance.timeOrigin + performance.now(), e: ['ex', 'ey', 'ez', 'vyt'].map(n => (+c.getPropertyValue('--' + n)).toFixed(2)).join(' '),
        A: W.map(n => (+w.getPropertyValue('--' + n)).toFixed(2)).join(' '), B: W.map(n => (+w2.getPropertyValue('--' + n)).toFixed(2)).join(' ')}; });
    for (let k = 0; k < 600; k++) {
      if (process.env.POLL) poll.push(await snap());
      const v = await L.state(t.p, ['X0', 'Z0']);
      if (!started && v.X0 < s.PAx + 120) { started = true; await t.cdp.send('Page.startScreencast', {format: 'jpeg', quality: 70, everyNthFrame: 1}); }
      if (v.Z0 < -300) break;
      await t.p.waitForTimeout(20);
    }
    for (const end = Date.now() + +(process.env.TAIL || 700); Date.now() < end;) { if (process.env.POLL) poll.push(await snap()); await t.p.waitForTimeout(20); }
    await t.cdp.send('Page.stopScreencast'); ctl.stop = true; await walk;
    const log = (await t.p.evaluate(() => { const l = window.__log; window.__log = null; return l; })) || [];
    const ls = []; for (const fr of frames) ls.push(await lum(t.p, fr));
    let bad = 0;
    for (let i = 1; i < frames.length - 1; i++) {
      const d = Math.min(Math.abs(ls[i][0] - ls[i - 1][0]), Math.abs(ls[i][0] - ls[i + 1][0]));
      if (d < 4 && ls[i][1] < 0.02) continue;
      bad++;
      const ts = frames[i].metadata.timestamp * 1000;
      fs.writeFileSync(`out/cast2/r${run}-${i}.jpg`, Buffer.from(frames[i].data, 'base64'));
      fs.writeFileSync(`out/cast2/r${run}-${i - 1}.jpg`, Buffer.from(frames[i - 1].data, 'base64'));
      console.log(`run ${run} frame ${i}: lum ${ls[i - 1][0].toFixed(0)} ${ls[i][0].toFixed(0)} ${ls[i + 1][0].toFixed(0)} black ${(ls[i][1] * 100).toFixed(1)}%`);
      for (const r of poll.filter(r => Math.abs(r.t - ts) < 150)) console.log(`  ${(r.t - ts).toFixed(0).padStart(5)} ${r.e} | A ${r.A} | B ${r.B}`);
      for (const r of log.filter(r => Math.abs(r.t - ts) < 120))
        console.log(`  ${(r.t - ts).toFixed(0).padStart(5)} eye ${r.ex.toFixed(1)} ${r.ey.toFixed(1)} ${r.ez.toFixed(1)} yaw ${r.vyt.toFixed(2)} ebh ${r.ebh} | A ${r.A} ${r.Av} | B ${r.B} ${r.Bv}`);
    }
    console.log(`run ${run}: ${frames.length} frames, ${log.length} rAFs, ${bad} flagged`);
    await t.b.close();
  }
})();
