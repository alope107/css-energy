// loadtime.js [-r rounds=6] [-n net=4g] [-c cpu=1] [-p path=/] [-t ms] <site> <site>…: how long a page takes to show, on two or more
// assembled sites (assemble.sh; the first one twice is the noise floor), each load a new Chromium with an empty cache, taken in turns.
//
//   for v in main mine; do …/deploy/assemble.sh css-fps /tmp/$v; done; node deploy/loadtime.js -p / /tmp/main /tmp/main /tmp/mine
//
// serve.js serves them over HTTP/2; Chromium holds the network to NETS and the CPU to 1/cpu. Printed: medians per site in ms from the
// navigation, and each round's ratio to the first site (median, quartiles), which is what to read on a busy machine:
//   KB     on the wire, all requests        text   the last of the page's HTML and CSS is in
//   first  the first content is drawn       all    the first frame after `text`: what the finished page looks like (textures may follow)
//   moves  the first frame that differs from that one: something moved      load   the load event
//   css, style, layout: the main thread's ms in each until `moves`
// The frames are the trace's screenshots (~one per frame drawn). -t: how long a load is watched (6000; more on a slow net or CPU).
const path = require('path'), { serve } = require('./serve.js');
const B = require('../shared/js/browser.js').profile('physics');     // (it finds playwright from the calling project's node_modules)
module.paths.push(path.join(__dirname, '..', 'css-physics', 'node_modules'));
const NETS = { none: null, fast: [50, 40], cable: [10, 28], '4g': [9, 85], slow4g: [1.6, 150] };     // Mbit/s down, ms per round trip
const at = (a, q) => { const v = a.filter(x => x >= 0).sort((x, y) => x - y), i = (v.length - 1) * q, k = Math.floor(i); return v.length ? v[k] + (i - k) * (v[Math.min(k + 1, v.length - 1)] - v[k]) : NaN; };

async function trace(site, page, net, cpu, ms) {
  const s = await serve(site, { h2: true }), b = await B.launch({ extraArgs: [`--ignore-certificate-errors-spki-list=${s.spki}`] });
  try {
    const p = await (await b.newContext({ viewport: { width: 1280, height: 800 } })).newPage(), c = await p.context().newCDPSession(p), ev = []; let bytes = 0;
    await c.send('Network.enable'); c.on('Network.loadingFinished', e => { bytes += e.encodedDataLength; }); c.on('Tracing.dataCollected', d => ev.push(...d.value));
    if (NETS[net]) await c.send('Network.emulateNetworkConditions', { offline: false, latency: NETS[net][1], downloadThroughput: NETS[net][0] * 125000, uploadThroughput: NETS[net][0] * 125000 });
    if (cpu > 1) await c.send('Emulation.setCPUThrottlingRate', { rate: cpu });
    // (from the page's own session: the browser's gives no screenshots)
    await c.send('Tracing.start', { transferMode: 'ReportEvents', traceConfig: { recordMode: 'recordAsMuchAsPossible', excludedCategories: ['*'],
      includedCategories: ['devtools.timeline', 'blink.user_timing', 'loading', 'disabled-by-default-devtools.screenshot'] } });
    p.goto(s.url + page).catch(() => {}); await new Promise(r => setTimeout(r, ms));
    const done = new Promise(r => c.once('Tracing.tracingComplete', r)); await c.send('Tracing.end'); await done;
    return { ev, bytes };
  } finally { await b.close(); await s.close(); }
}

function read({ ev, bytes }) {
  const nav = ev.filter(e => e.name === 'navigationStart' && /^https:/.test(e.args.data?.documentLoaderURL || '')).pop(), t0 = nav.ts;
  const mine = ev.filter(e => e.pid === nav.pid && e.ts >= t0), first = n => mine.find(e => e.name === n)?.ts;
  const url = {}; for (const e of mine) if (e.name === 'ResourceSendRequest') url[e.args.data.requestId] = e.args.data.url;
  const text = Math.max(...mine.filter(e => e.name === 'ResourceFinish' && !/^data:|\.(jpg|png|webp|avif|svg|ico|opus)$/.test((url[e.args.data.requestId] || 'data:').slice(0, 300)))
    .map(e => e.args.data.finishTime ? e.args.data.finishTime * 1e6 : e.ts));
  const seen = []; let last; for (const e of ev.filter(e => e.name === 'Screenshot' && e.ts > t0).sort((a, b) => a.ts - b.ts)) if (e.args.snapshot !== last) { last = e.args.snapshot; seen.push(e.ts); }
  const fcp = first('firstContentfulPaint'), [all, moves] = seen.filter(t => t > Math.max(text, fcp - 5000)), out = { KB: bytes / 1000 };     // (its frame's own time is within 5 ms of it)
  for (const [k, t] of Object.entries({ text, first: fcp, all, moves, load: first('loadEventEnd') })) out[k] = (t - t0) / 1000;
  // self time: a style pass inside a layout counts as style
  const KIND = { ParseAuthorStyleSheet: 'css', UpdateLayoutTree: 'style', Layout: 'layout' }, tid = mine.find(e => e.name === 'UpdateLayoutTree')?.tid, open = [];
  Object.assign(out, { css: 0, style: 0, layout: 0 });
  for (const e of mine.filter(e => e.ph === 'X' && e.tid === tid && KIND[e.name] && e.ts < (moves || Infinity)).sort((a, b) => a.ts - b.ts || b.dur - a.dur)) {
    while (open.length && open.at(-1).end <= e.ts) open.pop();
    if (open.length) out[open.at(-1).kind] -= e.dur / 1000;
    out[KIND[e.name]] += e.dur / 1000; open.push({ kind: KIND[e.name], end: e.ts + e.dur });
  }
  return out;
}

if (require.main === module) (async () => {
  const opt = { r: 6, n: '4g', c: 1, p: '/', t: 6000 }, sites = [], a = process.argv.slice(2);
  while (a.length) { const x = a.shift(); if (/^-[rncpt]$/.test(x)) opt[x[1]] = a.shift(); else sites.push(x); }
  if (sites.length < 2 || !(opt.n in NETS)) { console.error(`usage: loadtime.js [-r rounds] [-n ${Object.keys(NETS).join('|')}] [-c cpu] [-p path] [-t ms] <site> <site>…`); process.exit(2); }
  const got = sites.map(() => []);
  for (let r = 0; r < +opt.r; r++) for (let j = 0; j < sites.length; j++) { const k = (r + j) % sites.length; got[k][r] = read(await trace(sites[k], opt.p, opt.n, +opt.c, +opt.t)); }
  const cols = Object.keys(got[0][0]), w = Math.max(...sites.map(s => s.length)) + 5;
  console.log(`${opt.p}, ${opt.n}${opt.n === 'none' ? '' : ` (${NETS[opt.n][0]} Mbit/s, ${NETS[opt.n][1]} ms)`}, CPU x${opt.c}, ${opt.r} rounds\n${' '.repeat(w)}${cols.map(c => c.padStart(8)).join('')}`);
  sites.forEach((s, k) => console.log((`${k}: ` + s).padEnd(w) + cols.map(c => at(got[k].map(d => d[c]), .5).toFixed(0).padStart(8)).join('')));
  for (let k = 1; k < sites.length; k++) console.log(`${k}/0`.padEnd(w) + ['text', 'first', 'moves', 'load'].map(c => { const q = got[k].map((d, r) => d[c] / got[0][r][c]);
    return `  ${c} ${at(q, .5).toFixed(2)} (${at(q, .25).toFixed(2)}-${at(q, .75).toFixed(2)})`; }).join(''));
})();
