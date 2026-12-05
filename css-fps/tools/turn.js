// turn.js page.html [floor|wall|ceil] [runs]: the camera through a portal that isn't wall to wall. floor: walk into a
// floor portal A, out of wall portal B; wall: walk into wall portal A, out of a floor portal B; ceil: drop into a floor
// portal A under the player, out of a ceiling portal B. Screencasts every frame and prints, per run, the biggest change
// between two frames (mean |grey difference|, 0-255) against the run's median (a snap of the view stands out: walking
// changes a frame by a few), the camera's roll, pitch and eye offset right after the crossing, and how long the roll
// took to ease below 0.05 rad. SAVE=1 saves the frames around the biggest change to out/turn/. Harness only.
const L = require('./lib.js');
const fs = require('fs');
const MODE = process.argv[3] || 'floor', RUNS = +(process.argv[4] || 1);

async function diffs(p, frames) {
  return p.evaluate(async ds => {
    const grey = async d => { const im = new Image(); im.src = 'data:image/jpeg;base64,' + d; await im.decode();
      const w = 240, h = Math.round(im.height * 240 / im.width), c = new OffscreenCanvas(w, h), x = c.getContext('2d');
      x.drawImage(im, 0, 0, w, h); const px = x.getImageData(0, 0, w, Math.floor(h * 0.85)).data;   // (not the HUD)
      const g = new Float32Array(px.length / 4); for (let i = 0; i < g.length; i++) g[i] = (px[4 * i] + px[4 * i + 1] + px[4 * i + 2]) / 3; return g; };
    const out = []; let prev = null;
    for (const d of ds) { const g = await grey(d); if (prev) { let s = 0; for (let i = 0; i < g.length; i++) s += Math.abs(g[i] - prev[i]); out.push(s / g.length); } prev = g; }
    return out;
  }, frames.map(f => f.data));
}

(async () => {
  if (process.env.SAVE) fs.mkdirSync('out/turn', {recursive: true});
  for (let run = 0; run < RUNS; run++) {
    const t = await L.open(process.argv[2]);
    await t.p.waitForTimeout(2000);
    const c = t.info.consts, A = await L.arena(t);
    let key = 'ArrowUp', target;
    if (MODE === 'floor') {
      await L.tap(t, 'Enter'); await t.p.waitForTimeout(200);
      const [x, y] = await L.aim(t, [0, 0, 180]); await L.click(t, x, y); await t.p.waitForTimeout(400);
      await t.p.mouse.move(A.cx, A.cy);
    } else if (MODE === 'wall') {
      await L.tap(t, 'Enter'); await t.p.waitForTimeout(150); await L.tap(t, 'Enter'); await t.p.waitForTimeout(200);
      const [x, y] = await L.aim(t, [100, 0, 150]); await L.click(t, x, y); await t.p.waitForTimeout(400);
      const s = await L.state(t.p, ['PAx', 'PAy', 'PAz']);
      await L.face(t, [s.PAx, s.PAy, s.PAz]);
    } else {
      await L.tap(t, 'Enter'); await t.p.waitForTimeout(150); await L.tap(t, 'Enter'); await t.p.waitForTimeout(200);
      let [x, y] = await L.aim(t, [0, -c.CEIL, -150]); await L.click(t, x, y); await t.p.waitForTimeout(300);
      await L.tap(t, 'Enter'); await t.p.waitForTimeout(150); await L.tap(t, 'Enter'); await t.p.waitForTimeout(200);
      await t.p.mouse.move(A.cx, A.cy + (c.VH / 2 - 5) * A.u);      // look down as far as it goes
      for (let k = 0; k < 150 && (await L.state(t.p, ['PT'])).PT > -0.95; k++) await t.p.waitForTimeout(100);
      await t.p.mouse.move(A.cx, A.cy + 200 * A.u); await t.p.waitForTimeout(100);
      key = null; target = [A.cx, A.cy + 200 * A.u];
    }
    // the camera per rAF (the page's own values: what's drawn)
    await t.p.evaluate(() => { const cam = document.querySelector('.cam'), lk = document.querySelector('.look'); const t0 = performance.timeOrigin;
      const log = window.__c = []; const f = () => { if (window.__c !== log) return; const s = getComputedStyle(cam), l = getComputedStyle(lk);
        log.push([t0 + performance.now(), ...['ex', 'ey', 'ez', 'vyt'].map(n => +s.getPropertyValue('--' + n)), +l.getPropertyValue('--cpt'), +l.getPropertyValue('--crr'),
                  ...['cox', 'coy', 'coz'].map(n => +l.getPropertyValue('--' + n))]); requestAnimationFrame(f); }; requestAnimationFrame(f); });
    const frames = [];
    t.cdp.on('Page.screencastFrame', fr => { frames.push(fr); t.cdp.send('Page.screencastFrameAck', {sessionId: fr.sessionId}).catch(() => {}); });
    await t.cdp.send('Page.startScreencast', {format: 'jpeg', quality: 70, everyNthFrame: 1});
    const ctl = {}; let walk = null;
    if (key) walk = L.hold(t, key, 20000, {ctl, rate: 10}); else await L.click(t, ...target);
    // until the eye has jumped (the crossing) and 1.5 s more
    let jumped = 0;
    for (let k = 0; k < 600; k++) {
      await t.p.waitForTimeout(40);
      const lg = await t.p.evaluate(() => window.__c.slice(-2));
      if (!jumped && lg.length === 2 && Math.hypot(lg[1][1] - lg[0][1], lg[1][2] - lg[0][2], lg[1][3] - lg[0][3]) > 60) jumped = Date.now();
      if (jumped && Date.now() - jumped > (key ? 600 : 1500)) { ctl.stop = true; }
      if (jumped && Date.now() - jumped > 1500) break;
    }
    ctl.stop = true; if (walk) await walk;
    await t.cdp.send('Page.stopScreencast');
    const log = await t.p.evaluate(() => { const l = window.__c; window.__c = null; return l; });
    const d = await diffs(t.p, frames);
    const ix = log.findIndex((r, i) => i && Math.hypot(r[1] - log[i - 1][1], r[2] - log[i - 1][2], r[3] - log[i - 1][3]) > 60);
    const sorted = [...d].sort((a, b) => a - b), med = sorted[Math.floor(sorted.length / 2)] || 0;
    const mi = d.indexOf(Math.max(...d));
    let line = `run ${run} ${MODE}: ${frames.length} frames; biggest change ${d[mi] ? d[mi].toFixed(1) : '-'} (median ${med.toFixed(1)}, ratio ${(d[mi] / Math.max(0.1, med)).toFixed(1)})`;
    if (ix > 0) {
      const r = log[ix], tc = r[0];
      const settle = log.slice(ix).find(q => Math.abs(q[6]) < 0.05 && Math.hypot(q[7], q[8], q[9]) < 2);
      line += `; crossed: roll ${r[6].toFixed(2)} pitch ${r[5].toFixed(2)} (before ${log[ix - 1][5].toFixed(2)}), eye offset ${[r[7], r[8], r[9]].map(v => v.toFixed(0))}; ` +
              `upright after ${settle ? (settle[0] - tc).toFixed(0) + ' ms' : 'never'}`;
      if (process.env.ROWS) for (const q of log.slice(Math.max(0, ix - 2), ix + +process.env.ROWS)) console.log('   ', (q[0] - tc).toFixed(0).padStart(5), q.slice(1).map(v => v.toFixed(2)).join(' '));
      const ft = frames.map(fr => fr.metadata.timestamp * 1000);
      const near = ft.map((x, i) => [x - tc, i]).filter(([x]) => Math.abs(x) < 200);
      line += `\n  frame changes around the crossing (ms: change): ` + near.filter(([, i]) => i > 0).map(([x, i]) => `${x.toFixed(0)}: ${d[i - 1].toFixed(1)}`).join(', ');
    } else line += '; never crossed';
    console.log(line);
    if (process.env.SAVE) {     // the frames from 100 ms before the crossing to 600 ms after (or around the biggest change)
      const tc = ix > 0 ? log[ix][0] : null;
      frames.forEach((fr, i) => { const dt = tc === null ? (i - mi) * 40 : fr.metadata.timestamp * 1000 - tc;
        if (dt > -100 && dt < 600) fs.writeFileSync(`out/turn/${MODE}-r${run}-${String(i).padStart(3, '0')}-${dt.toFixed(0)}ms.jpg`, Buffer.from(fr.data, 'base64')); });
    }
    await t.b.close();
  }
})();
