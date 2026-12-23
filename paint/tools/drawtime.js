// drawtime.js — what drawing with the mouse costs, of two or more builds, interleaved (~1.5 min for three).
//
//   node tools/drawtime.js [-r rounds=8] [-t cpu throttle=1] [-w ms] siteA siteB …      (a site twice: the noise)
//
// Each site has its own server (HTTP/2) and browser, all open at once. A round is, on each site in turn, the order rotating,
// a 1.5 s zigzag over the canvas at ~1.4 px/ms (a cell a frame), a move every 4 ms, sent without waiting, in another colour than the
// last, so that every cell it crosses changes, then the wait until the cells are saved. Prints per site the main thread's
// time per frame (all of it, then style and layout), the frames a second, the time from the button's release until every cell
// it painted is saved (its writer's square covers the spinner) and the requests per painted cell. The main thread's times are CPU
// time, so other programs' load doesn't count; then each one's ratio to
// the first site of the same round, median and interquartile range: read the ratios. The first stroke, on a blank canvas, where
// every cell also loads its writer document, is printed apart. -w: each round loads the page anew and draws that long after,
// while the page is still reading.
const { serveH2, profileDir, sleep, readsOver } = require('./lib.js');
const q = (a, p) => { const v = [...a].sort((x, y) => x - y), i = (v.length - 1) * p, k = Math.floor(i); return v[k] + (i - k) * (v[Math.min(k + 1, v.length - 1)] - v[k]); };

(async () => {
  let rounds = 8, slow = 1, wait = 0; const sites = [];
  for (let a = process.argv.slice(2); a.length;) { const x = a.shift(); if (x === '-r') rounds = +a.shift(); else if (x === '-t') slow = +a.shift(); else if (x === '-w') wait = +a.shift(); else sites.push(x); }
  if (!sites.length) { console.error('usage: drawtime.js [-r rounds] [-t throttle] siteA siteB …'); process.exit(2); }
  const V = [];
  for (const site of sites) {
    const srv = await serveH2(site), prof = await profileDir(), c = await prof.ctx({ viewport: { width: 700, height: 760 }, extraArgs: srv.args }), pg = c.pages()[0] || await c.newPage();
    const over = wait ? () => {} : readsOver(pg), v = { site, srv, prof, c, pg, reqs: 0, r: [] }; pg.on('request', () => { v.reqs++; });
    await pg.goto(srv.base + '/', { timeout: 300000 }); await over();
    v.cdp = await c.newCDPSession(pg); await v.cdp.send('Performance.setTimeDomain', { timeDomain: 'threadTicks' }); await v.cdp.send('Performance.enable'); if (slow > 1) await v.cdp.send('Emulation.setCPUThrottlingRate', { rate: slow });
    v.box = await pg.evaluate(() => { const b = document.querySelector('.wrap').getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; }); V.push(v);
  }
  const metrics = async v => Object.fromEntries((await v.cdp.send('Performance.getMetrics')).metrics.map(m => [m.name, m.value]));
  const stroke = async (v, n) => {
    const col = 1 + n % 15, [x, y, w, h] = v.box, mouse = (type, p, buttons) => v.cdp.send('Input.dispatchMouseEvent', { type, x: p[0], y: p[1], button: buttons || type === 'mouseReleased' ? 'left' : 'none', buttons, clickCount: type === 'mouseMoved' ? 0 : 1 });
    const at = ms => { const d = ms * 1.4 / (w * .9), s = d % 2; return [x + w * (.05 + .9 * (s < 1 ? s : 2 - s)), y + h * (.05 + .9 * ((d / 5) % 1))]; };
    if (wait) { await v.pg.goto('about:blank'); await v.pg.goto(v.srv.base + '/', { waitUntil: 'commit' }); await sleep(wait); }
    await v.pg.evaluate(k => document.querySelector('#pc' + k).click(), col); await sleep(200); v.reqs = 0;
    await mouse('mouseMoved', at(0), 0); const a = await metrics(v), t0 = performance.now(), sent = [mouse('mousePressed', at(0), 1)];
    while (performance.now() - t0 < 1500) { await sleep(4); sent.push(mouse('mouseMoved', at(performance.now() - t0), 1)); }
    await Promise.all(sent); const b = await metrics(v), up = performance.now(), last = at(up - t0), wall = Date.now(); await mouse('mouseReleased', last, 0);
    // (read in the page: one look at every writer costs a round trip each from here)
    const [cells, saved] = await v.pg.evaluate(([k, t]) => new Promise(done => {
      const mine = [...document.querySelectorAll('.c')].filter(e => +getComputedStyle(e.querySelector('.l')).getPropertyValue('--L') === k); let left = mine;
      const look = () => { left = left.filter(e => ![...e.querySelectorAll('object')].some(o => o.checkVisibility() && o.contentDocument?.querySelector('b')?.offsetWidth > 0));
        if (!left.length || Date.now() - t > 60000) done([mine.length, left.length ? NaN : Date.now() - t]); else setTimeout(look, 20); }; look(); }), [col, wall]);
    await mouse('mouseMoved', [2, 2], 0); await sleep(300);
    const f = b.Frames && 0 || (b.LayoutCount - a.LayoutCount), per = k => (b[k] - a[k]) * 1000 / f;
    return { frame: per('TaskDuration'), style: per('RecalcStyleDuration'), layout: per('LayoutDuration'), fps: f * 1000 / (up - t0), saved, reqs: v.reqs / cells, cells };
  };
  for (const v of V) v.first = await stroke(v, 0);
  for (let r = 0; r < rounds; r++) for (let i = 0; i < V.length; i++) { const v = V[(r + i) % V.length]; v.r.push(await stroke(v, r + 1)); }
  const show = (s, k) => s[k] < 10 ? s[k].toFixed(2) : s[k].toFixed(0), KEYS = [['frame', 'ms main thread a frame'], ['style', 'style'], ['layout', 'layout'], ['fps', 'layouts a second'], ['saved', 'ms to saved'], ['reqs', 'requests a cell']];
  for (const v of V) {
    const med = Object.fromEntries(['cells', ...KEYS.map(k => k[0])].map(k => [k, q(v.r.map(s => s[k]), .5)]));
    console.log(`${v.site}: ` + KEYS.map(([k, n]) => `${show(med, k)} ${n}`).join(', ') + `, ${med.cells} cells\n    first stroke: ` + KEYS.map(([k, n]) => `${show(v.first, k)} ${n}`).join(', ') + `, ${v.first.cells} cells`);
    console.log('    ratio: ' + KEYS.map(([k]) => { const a = v.r.map((s, r) => s[k] / V[0].r[r][k]); return `${k} ${q(a, .5).toFixed(2)} (${q(a, .25).toFixed(2)}–${q(a, .75).toFixed(2)})`; }).join(', '));
  }
  await Promise.all(V.map(async v => { await v.c.close(); v.srv.stop(); v.prof.remove(); }));
})().catch(e => { console.error(e); process.exit(2); });
