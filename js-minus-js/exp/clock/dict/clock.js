// clock.js — the static clock (site/, mksite.py) in headless Chrome, served by paint's serve.js: wait for the last
// level, compare what its CSS shows with the harness's clock (UTC). Writes clock.png to OUT (default /tmp).
//   node exp/clock/dict/clock.js
const path = require('path'), { spawn } = require('child_process');
const B = require('../../../../shared/js/browser.js').profile('physics');
const PORT = 8790 + Math.floor(Math.random() * 100), WAIT = +(process.env.WAIT || 15000);

(async () => {
  const srv = spawn('node', [path.join(__dirname, '../../../../paint/serve.js'), path.join(__dirname, 'site'), String(PORT)],
    { stdio: process.env.LOG ? 'inherit' : 'ignore' });
  await new Promise(r => setTimeout(r, 500));
  const b = await B.launch();
  const p = await (await b.newContext({ viewport: { width: 1000, height: 600 } })).newPage();
  const t0 = Date.now();
  await p.goto(`http://localhost:${PORT}/`);
  let last = null;
  while (Date.now() - t0 < WAIT) {
    await p.waitForTimeout(500);
    for (const f of p.frames()) {
      if (f.isDetached()) continue;
      const r = await f.evaluate(() => {
        const c = document.querySelector('.clock');
        if (!c) return null;
        const cs = getComputedStyle(c), v = n => +cs.getPropertyValue(n);
        return { url: location.pathname, A: v('--A'), B: v('--B'), f: v('--f'), el: v('--el'), now: Date.now() };
      }).catch(() => null);
      if (r) last = r;
    }
    if (last) break;
  }
  if (!last) { console.log('no clock after', WAIT, 'ms; frames:', p.frames().map(f => f.url()).join(' ')); }
  else {
    await p.waitForTimeout(2000);
    const f = p.frames().find(f => !f.isDetached() && f.url().endsWith(last.url));
    const r = await f.evaluate(() => {
      const cs = getComputedStyle(document.querySelector('.clock')), v = n => +cs.getPropertyValue(n);
      return { A: v('--A'), B: v('--B'), f: v('--f'), el: v('--el'), now: Date.now() };
    });
    const y = 2000 + Math.floor(r.A / 416), mo = Math.floor(r.A / 32) % 13, d = r.A % 32;
    const t = r.B * 60 + r.f + r.el, css = Date.UTC(y, mo - 1, d) + t * 1000;
    console.log(`found in ${((last.now - t0) / 1000).toFixed(1)} s at ${last.url}`);
    console.log(`CSS shows   ${new Date(css).toISOString().slice(0, 19)}Z  (second ${r.f} + ${r.el} s since)`);
    console.log(`harness     ${new Date(r.now).toISOString().slice(0, 19)}Z  difference ${((css - r.now) / 1000).toFixed(1)} s (CSS counts whole seconds)`);
  }
  await p.screenshot({ path: path.join(process.env.OUT || '/tmp', 'clock.png') });
  await b.close(); srv.kill();
})();
