// clock.js — the static clock (site/, mksite.py) in headless Chrome, served by paint's serve.js: wait for the last
// level, compare what its CSS shows with the harness's clock (UTC). Writes clock.png to OUT (default /tmp).
//   node exp/clock/dict/clock.js        a fresh on-disk profile (paint's launcher), as a visitor's Chrome has
//   MEM=1 node exp/clock/dict/clock.js  an in-memory one (incognito's store: a dictionary is usable at once)
//   REVISIT=ms                          visit, wait ms, then measure a second visit in the same profile
const path = require('path'), { spawn } = require('child_process');
const B = require('../../../../shared/js/browser.js').profile('physics');
const PORT = 8790 + Math.floor(Math.random() * 100), WAIT = +(process.env.WAIT || 40000);

(async () => {
  const srv = spawn('node', [path.join(__dirname, '../../../../paint/serve.js'), path.join(__dirname, 'site'), String(PORT)],
    { stdio: process.env.LOG ? 'inherit' : 'ignore' });
  await new Promise(r => setTimeout(r, 500));
  const b = await B.launch();
  const prof = process.env.MEM ? null : await require('../../../../paint/tools/lib.js').profileDir();
  const ctx = prof ? await prof.ctx({ viewport: { width: 1000, height: 600 } }) : await b.newContext({ viewport: { width: 1000, height: 600 } });
  const p = ctx.pages()[0] || await ctx.newPage();
  if (process.env.REVISIT) {      // a first visit, then measure the next one in the same profile
    await p.goto(`http://localhost:${PORT}/`); await p.waitForTimeout(+process.env.REVISIT);
    await p.goto('about:blank');
  }
  const t0 = Date.now();
  await p.goto(`http://localhost:${PORT}/`);
  let last = null;
  while (Date.now() - t0 < WAIT) {
    await p.waitForTimeout(500);
    for (const f of p.frames()) {
      if (f.isDetached()) continue;
      const r = await f.evaluate(() => {
        const c = document.querySelector('.clock');
        if (!c || getComputedStyle(c).getPropertyValue('--set').trim() !== '1') return null;
        const cs = getComputedStyle(c), v = n => +cs.getPropertyValue(n);
        return { url: location.pathname, A: v('--A'), B: v('--B'), f: v('--f'), el: v('--el'), now: Date.now() };
      }).catch(() => null);
      if (r) last = r;
    }
    if (last) break;
  }
  if (!last) {
    console.log('no clock after', WAIT, 'ms; each level:');
    for (const f of p.frames()) {
      if (f.isDetached()) continue;
      console.log(' ', await f.evaluate(() => {
        const q = s => document.querySelector(s), v = (s, n) => getComputedStyle(q(s)).getPropertyValue(n).trim();
        if (!q('.g3')) return location.pathname + ' (not a level)';
        const pairs = [...document.querySelectorAll('.prs > i')].map(e => e.getBoundingClientRect().width ? e.className[0] : '.').join('');
        return `${location.pathname}  nreg ${v('.g1', '--nreg')}  rdy ${v('.g2', '--rdy')}  alive ${v('.g3', '--al')} dead ${v('.g3', '--idx')} set ${v('.g3', '--set')}  pairs ${pairs}`;
      }).catch(e => f.url() + ' ' + e.message.split('\n')[0]));
    }
  }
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
  if (prof) { await ctx.close(); prof.remove(); }
  await b.close(); srv.kill();
})();
