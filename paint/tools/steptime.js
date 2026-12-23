// steptime.js — what each step of painting costs the page's main thread, of one or more builds, interleaved (~1 min for three).
//
//   node tools/steptime.js [-r rounds=4] siteA siteB …                      (a site twice: the noise)
//
// Per round and site, with real input through CDP: the pointer moves to the palette, picks a colour, moves over the canvas, to the
// next cell, presses, drags four cells on, one at a time, and releases. A step ends two frames after its input. Prints the medians, in
// ms of the main thread's own CPU time (threadTicks: another program's load adds to it, but far less than to wall time):
// style / layout / all tasks. The pages are served without their reads (the probes' URLs cut from the markup, the elements kept), so that
// they load at once; tools/drawtime.js draws on the whole page.
const fs = require('fs'), path = require('path');
const { serveH2, profileDir, sleep } = require('./lib.js');

(async () => {
  const sites = process.argv.slice(2); let rounds = 4; if (sites[0] === '-r') { rounds = +sites[1]; sites.splice(0, 2); }
  if (!sites.length) { console.error('usage: steptime.js [-r rounds] siteA siteB …'); process.exit(2); }
  const P = [];
  try {
    for (const site of sites) {
      const p = { site, srv: await serveH2(site), prof: await profileDir(), t: {} }; P.push(p);
      p.ctx = await p.prof.ctx({ viewport: { width: 700, height: 760 }, extraArgs: p.srv.args }); p.pg = p.ctx.pages()[0] || await p.ctx.newPage();
      const html = fs.readFileSync(path.join(site, 'index.html'), 'utf8').replace(/ style="content:url\(\/c\/[^"]*"/g, '');
      await p.pg.route('**/', r => r.fulfill({ body: html, contentType: 'text/html' }));
      await p.pg.goto(p.srv.base + '/', { timeout: 120000 }); await sleep(300);
      p.cdp = await p.ctx.newCDPSession(p.pg); await p.cdp.send('Performance.enable', { timeDomain: 'threadTicks' });
      p.at = await p.pg.evaluate(() => ['.c', '.pal label'].map(s => [...document.querySelectorAll(s)].map(e => { const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; })));
    }
    for (let r = 0; r < rounds; r++) for (let i = 0; i < P.length; i++) {
      const p = P[(r + i) % P.length], [cell, colour] = p.at;
      const now = async () => { const m = Object.fromEntries((await p.cdp.send('Performance.getMetrics')).metrics.map(x => [x.name, x.value * 1000])); return [m.RecalcStyleDuration, m.LayoutDuration, m.TaskDuration]; };
      const ev = (type, [x, y], buttons) => p.cdp.send('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons, clickCount: type === 'mouseMoved' ? 0 : 1 });
      const step = async (name, ...events) => { const a = await now(); for (const e of events) await ev(...e);
        await p.pg.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))); (p.t[name] ||= []).push((await now()).map((b, j) => b - a[j])); };
      const W = p.at[0].filter(([, y]) => y === cell[0][1]).length, k = W * (2 + r % (cell.length / W - 3)) + 3, c = colour[2 + r % 13];
      await step('to the palette', ['mouseMoved', c, 0]);
      await step('pick', ['mousePressed', c, 1], ['mouseReleased', c, 0]);
      await step('to the canvas', ['mouseMoved', cell[k], 0]);
      await step('to the next cell', ['mouseMoved', cell[k + 1], 0]);
      await step('press', ['mousePressed', cell[k + 1], 1]);
      for (let j = 2; j < 6; j++) await step('drag, a cell', ['mouseMoved', cell[k + j], 1]);
      await step('release', ['mouseReleased', cell[k + 5], 0]);
      await sleep(1000);
    }
    const mid = a => [...a].sort((x, y) => x - y)[a.length >> 1];
    console.log(''.padEnd(18) + P.map(p => p.site.replace(/\/$/, '').split('/').pop().padEnd(24)).join('') + '(style / layout / all, ms)');
    for (const n of Object.keys(P[0].t)) console.log(n.padEnd(18) + P.map(p => [0, 1, 2].map(j => mid(p.t[n].map(x => x[j])).toFixed(1)).join(' / ').padEnd(24)).join(''));
  } finally { for (const p of P) { if (p.ctx) await p.ctx.close(); p.srv.stop(); p.prof.remove(); } }
})().catch(e => { console.error(e); process.exit(2); });
