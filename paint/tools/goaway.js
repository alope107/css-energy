// goaway.js — reads under connection churn: 480 random cells, then reloads, each checked after the second look (~1 min).
//
//   node tools/goaway.js [loads] [base]       (default 5 loads; base defaults to a local serve.js)
//
// Locally it serves site/ over HTTP/2 with `--goaway 10000`, as Cloudflare ends every connection after 10,000
// requests (GOAWAY=N: after N, to force connection ends inside every load), with a throwaway certificate (lib.js
// serveH2). A base URL (https://…) runs it against a deployment instead. Per load it prints the cells the first pass lost,
// with the error of the probe that should have decoded, the probes of the second look (none unless a canary was lost), and
// the cells still wrong after it: `PASS load N: …` or `FAIL load N: …`, then `PASS n/n` or `FAIL k of n: loads`
// (../../shared/js/verdict.js); exit 1 if any cell is wrong in the end, 2 on a crash.
const path = require('path');
const { PAINT, serveH2, profileDir, sleep } = require('./lib.js');
const V = require('../../shared/js/verdict.js')();

const N = 480, LOADS = +(process.argv[2] || 5), BASE = process.argv[3];
let rnd = 7;
const rand = n => { rnd ^= rnd << 13; rnd >>>= 0; rnd ^= rnd >>> 17; rnd ^= rnd << 5; rnd >>>= 0; return rnd % n; };
const want = [...Array(N)].map(() => rand(16));

(async () => {
  const srv = BASE ? { base: BASE.replace(/\/$/, ''), args: [], stop() {} } : await serveH2(path.join(PAINT, 'site'), '--goaway', String(process.env.GOAWAY || 10000));
  const prof = await profileDir();
  try {
    const ctx = await prof.ctx({ viewport: { width: 700, height: 760 }, extraArgs: srv.args });
    const pg = ctx.pages()[0] || await ctx.newPage();

    // Write every cell from one document: a mask-image per cell registers its dictionary.
    await pg.goto(srv.base + '/c/0/w');
    let pending = N;
    const settle = r => { if (/\/d\//.test(r.url())) pending--; };
    pg.on('requestfinished', settle); pg.on('requestfailed', settle);
    await pg.evaluate(w => { document.querySelector('.k').innerHTML = w.map((v, k) =>
      `<i style="position:absolute;width:1px;height:1px;mask-image:url(/c/${k}/d/${v}.png)"></i>`).join(''); }, want);
    while (pending > 0) await sleep(250);
    pg.off('requestfinished', settle); pg.off('requestfailed', settle);
    await sleep(10000);                                      // 480 registrations take a few seconds to commit

    const cdp = await ctx.newCDPSession(pg);
    await cdp.send('Network.enable');
    for (let load = 0; load < LOADS; load++) {
      const kind = new Map(), fails = new Map(); let last = Date.now(), retries = 0;
      const on = (ev, f) => cdp.on('Network.' + ev, e => { last = Date.now(); f(e); });
      on('requestWillBeSent', e => { const u = e.request.url;
        if (/\/r\/2\//.test(u)) { kind.set(e.requestId, u); retries++; } else if (/\/r\//.test(u)) kind.set(e.requestId, u); });
      on('loadingFailed', e => { if (kind.has(e.requestId)) fails.set(kind.get(e.requestId), e.errorText); });
      on('loadingFinished', () => {});
      const t0 = Date.now();
      await pg.goto(srv.base + '/', { waitUntil: 'commit' });
      await sleep(5000);
      while (Date.now() - last < 8000 && Date.now() - t0 < 300000) await sleep(500);   // quiet: both passes done
      // a cell's colour + 1, and what the first pass had found of it: what the box around the second look's row leaves of .v0, 17 steps wide
      const [rd, w] = await pg.evaluate(() => [[...document.querySelectorAll('.rt')].map(e => { const w = x => parseFloat(getComputedStyle(x).width), v0 = w(e.closest('.v0'));
        return Math.round((v0 - w(e.parentElement)) / (v0 / 17)); }),
        [...document.querySelectorAll('.px')].map(e => +getComputedStyle(e).getPropertyValue('--rv') + 1)]);
      const lost = [...Array(N).keys()].filter(k => rd[k] !== want[k] + 1);
      const wrong = [...Array(N).keys()].filter(k => w[k] !== want[k] + 1);
      const why = {}; for (const k of lost) { const e = fails.get(`${srv.base}/c/${k}/r/${want[k]}.png`) || 'no CDP event';
        why[e] = (why[e] || 0) + 1; }
      V.ok(`load ${load}`, !wrong.length, `${((Date.now() - t0) / 1000).toFixed(0)} s, first pass lost ` +
        `${lost.length} ${JSON.stringify(why)}, second look ${retries} probes, wrong after it ${wrong.length}` +
        (wrong.length ? ` (cells ${wrong.slice(0, 8).join(' ')})` : ''));
      for (const ev of ['requestWillBeSent', 'loadingFailed', 'loadingFinished']) cdp.removeAllListeners('Network.' + ev);
    }
    await ctx.close();
  } finally { srv.stop(); prof.remove(); }
})().then(V.done, V.crash);
