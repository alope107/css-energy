// loadtime.js — how long a saved picture takes to load, of one or more builds, interleaved (~1 min for two).
//
//   node tools/loadtime.js [-r rounds=6] [-n cells painted=480] [-g goaway] [--slow] [--h2] siteA siteB …      (a site twice: the noise)
//
// Each site has its own server, profile and browser. The picture is written once (every dictionary from one document, as
// tools/goaway.js does); a round then loads it on each site in turn, the order rotating. Per load, from the page's own
// resource timings: `c0-3` to `c12-15`, when half of the cells painted in those colours had theirs, `half` and `all`,
// when half and all of the painted cells' colours had arrived, `load`, the load event, `quiet`, when the last probe (the
// second pass included) was over; `reqs`, the probes sent; and from Chrome the CPU seconds of the renderer, the network
// service and the browser process until then. Every load checks the picture: a wrong cell makes the exit status 1. Prints
// per site the medians, and the ratio to the first site of the same round, median and interquartile range: read the ratios.
// --h2: over HTTP/2 with a throwaway certificate, as Cloudflare serves it. -g N: ends each connection after N requests, as
// Cloudflare does after 10,000 (serve.js --goaway). --slow: every answer 200 ms later, 100 requests open at a time.
const { serve, serveH2, profileDir, sleep } = require('./lib.js');

const q = (a, p) => { const v = [...a].sort((x, y) => x - y), i = (v.length - 1) * p, k = Math.floor(i); return v.length ? v[k] + (i - k) * (v[Math.min(k + 1, v.length - 1)] - v[k]) : NaN; };
let rnd = 7;
const rand = n => { rnd ^= rnd << 13; rnd >>>= 0; rnd ^= rnd >>> 17; rnd ^= rnd << 5; rnd >>>= 0; return rnd % n; };

(async () => {
  let rounds = 6, n = 480, goaway = 0, h2 = false, slow = false; const sites = [];
  for (let a = process.argv.slice(2); a.length;) { const x = a.shift();
    if (x === '-r') rounds = +a.shift(); else if (x === '-n') n = +a.shift(); else if (x === '-g') { goaway = +a.shift(); h2 = true; } else if (x === '--slow') h2 = slow = true; else if (x === '--h2') h2 = true; else sites.push(x); }
  if (!sites.length) { console.error('usage: loadtime.js [-r rounds] [-n cells] [--h2] [--slow] [-g goaway] siteA siteB …'); process.exit(2); }
  let bad = 0;
  const V = [], PIC = {};               // (one picture for all: with one each, the same page twice differed by a fifth in a group of colours)
  for (const site of sites) {
    const srv = await (h2 ? serveH2(site, ...(goaway ? ['--goaway', String(goaway)] : []), ...(slow ? ['--delay', '200', '--streams', '100'] : [])) : serve(site)), prof = await profileDir();
    const ctx = await prof.ctx({ viewport: { width: 700, height: 760 }, extraArgs: srv.args || [] }), pg = ctx.pages()[0] || await ctx.newPage();
    await pg.addInitScript(() => performance.setResourceTimingBufferSize(40000));
    await pg.goto(srv.base + '/', { waitUntil: 'commit' });
    await pg.waitForSelector('.pal', { state: 'attached' });
    const N = await pg.evaluate(() => document.querySelectorAll('.c').length), want = PIC[N] ||= Array(N).fill(-1);
    for (let left = Math.min(n, N) - want.filter(c => c >= 0).length; left;) { const k = rand(N); if (want[k] < 0) { want[k] = rand(16); left--; } }
    V.push({ site, srv, prof, ctx, pg, want, N, rows: [] });
  }
  // the picture, written from one document per site; a write that failed is asked for again under a new URL
  for (const v of V) {
    await v.pg.goto(v.srv.base + '/c/0/w');
    for (let left = v.want.map((c, k) => [k, c]).filter(([, c]) => c >= 0), n = 0; left.length; n++) {
      if (n === 5) throw new Error(`${left.length} writes failed 5 times: ${[...new Set(v.why)].join(', ')}`);
      const open = new Map(left.map(([k, c]) => [`${v.srv.base}/c/${k}/d/${c}.png?s${n}`, [k, c]])), failed = []; v.why = [];
      const end = r => { open.delete(r.url()); }, fail = r => { if (open.has(r.url())) { failed.push(open.get(r.url())); v.why.push(r.failure().errorText); open.delete(r.url()); } };
      v.pg.on('requestfinished', end); v.pg.on('requestfailed', fail);
      await v.pg.evaluate(urls => { const X = 'http://www.w3.org/1999/xhtml', d = document.createElementNS(X, 'div');      // (a writer page is SVG since 2026-12-23)
        for (const u of urls) { const i = document.createElementNS(X, 'i'); i.setAttribute('style', `position:absolute;width:1px;height:1px;mask-image:url(${u})`); d.append(i); }
        (document.querySelector('foreignObject') || document.body).append(d); }, [...open.keys()]);
      while (open.size) await sleep(100);
      v.pg.off('requestfinished', end); v.pg.off('requestfailed', fail);
      if (failed.length) console.error(`${v.site}: ${failed.length} writes failed (${[...new Set(v.why)].join(', ')}), asking again`);
      left = failed;
    }
  }
  await sleep(8000);                       // (480 registrations take a few seconds to commit)
  const cpu = async v => { const c = await v.ctx.browser()?.newBrowserCDPSession?.() || await v.ctx.newCDPSession(v.pg);
    const { processInfo } = await c.send('SystemInfo.getProcessInfo').catch(() => ({ processInfo: [] })); await c.detach();
    const by = {}; for (const p of processInfo) by[p.type] = (by[p.type] || 0) + p.cpuTime; return by; };
  const load = async v => {
    const c0 = await cpu(v), t0 = Date.now(); await v.pg.goto(v.srv.base + '/', { waitUntil: 'commit' });
    const look = () => v.pg.evaluate(() => { const r = performance.getEntriesByType('resource').filter(e => /\/r\//.test(e.name)); const n = performance.getEntriesByType('navigation')[0];
      return { done: r.length, last: Math.max(0, ...r.map(e => e.responseEnd)), load: n.loadEventEnd, now: performance.now() }; });
    let s; do { await sleep(300); s = await look(); } while (!(s.load && s.now - Math.max(s.last, s.load) > 4500) && Date.now() - t0 < 180000);
    const r = await v.pg.evaluate(want => {
      const end = {}; for (const e of performance.getEntriesByType('resource')) { const m = e.name.match(/\/c\/(\d+)\/r\/(?:2\/)?(\d+)\.png/); if (m && want[m[1]] === +m[2]) end[m[1]] = Math.max(end[m[1]] || 0, e.responseEnd); }
      const t = Object.values(end).sort((a, b) => a - b);
      const got = [...document.querySelectorAll('.px')].map(e => +getComputedStyle(e).getPropertyValue('--rv'));
      const by = [0, 1, 2, 3].map(g => { const u = Object.keys(end).filter(k => want[k] >> 2 === g).map(k => end[k]).sort((a, b) => a - b); return u[u.length >> 1] || 0; });
      return { by, half: t[t.length >> 1] || 0, all: t[t.length - 1] || 0, wrong: got.filter((g, k) => g !== want[k]).length }; }, v.want);
    const c1 = await cpu(v);
    return { ...Object.fromEntries(r.by.map((x, g) => [`c${4 * g}-${4 * g + 3}`, x / 1000])), half: r.half / 1000, all: r.all / 1000, load: s.load / 1000, quiet: s.last / 1000, reqs: s.done, wrong: r.wrong,
      renderer: (c1.renderer || 0) - (c0.renderer || 0), net: (c1['network.mojom.NetworkService'] || c1.utility || 0) - (c0['network.mojom.NetworkService'] || c0.utility || 0), browser: (c1.browser || 0) - (c0.browser || 0) };
  };
  if (process.env.WARM !== '0') for (const v of V) await load(v);         // (the first load after the writes isn't counted)
  for (let r = 0; r < rounds; r++) for (let i = 0; i < V.length; i++) { const v = V[(r + i) % V.length], x = await load(v); v.rows.push(x); bad += x.wrong;
    if (process.env.V) console.error(r, v.site, JSON.stringify(x, (k, y) => typeof y === 'number' ? +y.toFixed(2) : y)); }
  const F = ['c0-3', 'c4-7', 'c8-11', 'c12-15', 'half', 'all', 'load', 'quiet', 'reqs', 'renderer', 'net', 'browser'];
  for (const v of V) {
    console.log(`${v.site}: ` + F.map(f => `${f} ${q(v.rows.map(x => x[f]), .5).toFixed(f === 'reqs' ? 0 : 2)}`).join(', ') + ` (s), wrong cells ${v.rows.reduce((a, x) => a + x.wrong, 0)}`);
    if (v !== V[0]) console.log('   ratio: ' + F.map(f => { const x = v.rows.map((y, r) => y[f] / V[0].rows[r][f]); return `${f} ${q(x, .5).toFixed(2)} (${q(x, .25).toFixed(2)}–${q(x, .75).toFixed(2)})`; }).join(', '));
  }
  await Promise.all(V.map(async v => { await v.ctx.close(); v.srv.stop(); v.prof.remove(); }));
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
