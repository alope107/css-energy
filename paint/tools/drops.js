// drops.js — writes, then reads, whose requests are lost: the page asks again, and the paint survives a reload (~15 s).
//
//   node tools/drops.js [site]
//
// A proxy in front of serve.js (HTTP/2, so that a request left hanging holds up no other) loses the requests of some cells'
// writes: ended without an answer, as when Cloudflare ends a connection, never answered, or answered in half. The writer
// asks for a lost image again after 8 s (build.py RETRY); a writer document that fails falls back to the one nested in its
// <object>; one that hangs is given up after 15 s, the cell's second after 60 s, and the cell goes on with its next writer
// (build.py HANG). The page's clock runs 16 times as fast through those waits. Checked: the spinner stays uncovered while a
// write is lost, every write is saved in the end, and a reload reads every colour, though a run of its reads is lost too, and the
// sentinel the next ones wait for (build.py GATES). The canvas has its first four rows only (lib.js firstRows), so it loads in seconds. `PASS name: …` / `FAIL name: …`, then `PASS n/n` (../../shared/js/verdict.js).
const http = require('http'), http2 = require('http2'), path = require('path');
const { PAINT, serve, certificate, profileDir, sleep, waitWrites, firstRows, clockRate, readsOver } = require('./lib.js');
const V = require('../../shared/js/verdict.js')();

const COL = 6, ROWS = 4, RATE = 16;
// The reads the reload loses: the second wave's (colours 4 to 7, COL among them) of 25 neighbouring cells with the canaries between
// them, as a run in Chrome's queue is lost, that wave's first sentinel and the next one's second (build.py WAVES, canaries, GATES).
// By name, not by their place in the order they come in: on a busy machine two waves overlapped, and the 501st to 600th read were
// another colour's (2026-12-24).
const RUN = [25, 49], inRun = k => +k >= RUN[0] && +k <= RUN[1];
const readLost = url => { const [, k, v] = url.match(/^\/c\/(\d+)\/r\/(\d+)\.png$/) || [], [, c] = url.match(/^\/s\.png\?2c(\d+)$/) || [];
  return url === '/s.png?2' || url === '/s.png?3b' || (k ? inRun(k) && v >> 2 === 1 : c !== undefined && inRun(c)); };
// What is lost, for which cells: `how` a request of a write ends: 'close', 'hang', 'half', or nothing: it is passed on. It is
// asked with { image: the write itself, not a writer document; again: a retry of one; writer: 0 to 2; fallback: that writer's
// second document }. An image's retries are lost too until the spinners have been looked at once (`looked`): on a busy machine
// that look can come after the first retry, and would find every write saved.
let looked = false;
const LOSE = {
  'image closed': [[30, 52, 74, 5], q => q.image && !(q.again && looked) && 'close'],
  'image hung': [[57, 19], q => q.image && !(q.again && looked) && 'hang'],
  'document closed': [[84, 9, 33, 61], q => q.writer === 0 && !q.fallback && 'close'],
  'document hung': [[38, 93], q => q.writer === 0 && 'hang'],
  'document cut short': [[13], q => q.writer === 0 && 'half'],
  'document closed, its fallback hung': [[66], q => q.writer === 0 && (q.fallback ? 'hang' : 'close')],
  'document closed, its fallback too': [[88], q => q.writer === 0 && 'close'],
  'document hung, the next writer\'s too': [[2], q => q.writer < 2 && 'hang'],
  'nothing lost': [[40, 11, 70, 90, 26, 47], () => ''],
};

(async () => {
  const srv = await serve(process.argv[2] || path.join(PAINT, 'site')), up = new URL(srv.base), lost = new Set(), answered = new Set(), docs = {}, tls = certificate(), dropped = new Set(); let reloading = false;
  const proxy = http2.createSecureServer({ key: tls.key, cert: tls.cert }, (q, r) => {
    if (reloading && readLost(q.url)) { dropped.add(q.url); r.on('error', () => {}); return r.stream.close(http2.constants.NGHTTP2_INTERNAL_ERROR); }
    const [, k, what, query] = q.url.match(/^\/c\/(\d+)\/([dw])\b[^?]*\??(.*)/) || [], kase = k && Object.values(LOSE).find(([ks]) => ks.includes(+k));
    const doc = +query || 1, how = kase && kase[1](what === 'd' ? { image: true, again: query.includes('r') } : { writer: (doc - 1) >> 1, fallback: doc % 2 === 0 });
    r.on('error', () => {}); if (how) lost.add(+k);
    if (what === 'w') (docs[k] = docs[k] || []).push((doc - 1) >> 1);
    if (how === 'close') return r.stream.close(http2.constants.NGHTTP2_INTERNAL_ERROR);
    if (how === 'hang') return;
    if (what === 'd') answered.add(+k);
    http.get({ host: up.hostname, port: up.port, path: q.url }, a => {
      const got = [], { connection, 'keep-alive': _, 'transfer-encoding': __, 'content-length': ___, date, ...headers } = a.headers;
      a.on('data', d => got.push(d)).on('end', () => { const all = Buffer.concat(got); if (r.stream.destroyed) return;
        r.writeHead(a.statusCode, headers);
        if (how === 'half') r.write(all.subarray(0, all.length / 2)); else r.end(q.url === '/' ? firstRows(all.toString(), ROWS) : all); });
    });
  });
  proxy.on('sessionError', () => {}); await new Promise(ok => proxy.listen(0, 'localhost', ok));
  const url = `https://localhost:${proxy.address().port}/`, prof = await profileDir();
  try {
    const c = await prof.ctx({ viewport: { width: 700, height: 760 }, extraArgs: tls.args }), pg = c.pages()[0] || await c.newPage(), cdp = await c.newCDPSession(pg);
    // the reads first, or the writes would wait behind them
    const over = readsOver(pg); await pg.goto(url, { timeout: 120000 }); await over();

    const all = Object.values(LOSE).flatMap(([ks]) => ks), losing = all.filter(k => !LOSE['nothing lost'][0].includes(k));
    await pg.click(`label[for=pc${COL}]`);
    for (const k of all) {
      const b = await pg.locator('.c').nth(k).boundingBox();
      await pg.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
    }
    await pg.mouse.move(2, 2);
    const running = () => pg.evaluate(() => [...document.querySelectorAll('.q')].some(e => getComputedStyle(e).getPropertyValue('--d') !== '0'));
    while (await running()) await sleep(50);
    const early = all.filter(k => Math.max(...docs[k] || [0]) > 0);        // (writer 1's document, at the page's own pace)
    // look, then see what the proxy had answered by then: a cell shown as saved must have had an answer
    let pending = all, first = 0; const t0 = Date.now(), lies = new Set();
    do {
      ({ pending } = await waitWrites(pg, all, 0));
      for (const k of all) if (!pending.includes(k) && !answered.has(k)) lies.add(k);
      if (!first) { first = pending.length; looked = true; await clockRate(cdp, RATE); }
      await sleep(250);
    } while (pending.length && Date.now() - t0 < 30000);                  // (8 minutes by the page's clock)
    V.ok('requests lost', losing.every(k => lost.has(k)), `of ${lost.size} cells among ${all.length}`);
    V.ok('no spinner covered before its write was answered', !lies.size, `${first} still spinning at first` + (lies.size ? `, covered too early: ${[...lies].join(' ')}` : ''));
    V.ok('every write saved', !pending.length, `${all.length - pending.length} of ${all.length}, ${((Date.now() - t0) / 1000).toFixed(1)} s after the last click` + (pending.length ? `, still saving: ${pending.join(' ')}` : ''));

    const more = LOSE['nothing lost'][0].filter(k => docs[k].length !== 1);
    V.ok('one document a cell, the next only after a wait', !early.length && !more.length, `${early.length} cells asked for their next writer at once, ${more.length} that lost nothing asked for more than one document`);

    await sleep(500); await clockRate(cdp, 4); reloading = true; await pg.reload({ timeout: 120000 });     // (and loses readLost's)
    // Until every cell reads back, 30 s at most (a write that was lost never does). One look isn't enough: Chrome now and
    // then refuses a few hundred of the reads (net::ERR_INSUFFICIENT_RESOURCES, 15 neighbouring cells once), and the
    // page reads those cells again seconds after its load event (docs/ARCHITECTURE.md#retry).
    const read = () => pg.evaluate(() => [...document.querySelectorAll('.px')].map(e => +getComputedStyle(e).getPropertyValue('--rv')));
    let got = await read();
    for (const t = Date.now(); all.some(k => got[k] !== COL) && Date.now() - t < 30000; got = await read()) await sleep(250);
    const hit = all.filter(k => dropped.has(`/c/${k}/r/${COL}.png`)), blank = hit.filter(k => got[k] !== COL), run = all.filter(inRun);
    V.ok('reads lost are asked for again', hit.length === run.length && !blank.length, `${dropped.size} requests lost; ${hit.length - blank.length} of the ${run.length} painted cells that lost theirs read back` + (blank.length ? ` (cell ${blank[0]}: ${got[blank[0]]})` : ''));
    for (const [n, [ks]] of Object.entries(LOSE)) {
      const bad = ks.filter(k => got[k] !== COL);
      V.ok(`after a reload: ${n}`, !bad.length, `${ks.length - bad.length} of ${ks.length} cells read back` + (bad.length ? ` (cell ${bad[0]}: ${got[bad[0]]})` : ''));
    }
    await c.close();
  } finally { proxy.close(); srv.stop(); prof.remove(); }
})().then(V.done, V.crash);
