// drops.js — writes whose requests are lost: the page asks again, and the paint survives a reload (~30 s).
//
//   node tools/drops.js [site]
//
// A proxy in front of serve.js loses the first requests of some cells' writes: closed without an answer (as when
// Cloudflare ends a connection: Chrome sends a reset request once more by itself, so two in a row), or never answered.
// The writer asks for a lost image again after 8 s (build.py RETRY); a lost writer document falls back to the one
// nested in its <object>. Checked: the spinner stays uncovered while a write is lost, every write is saved in the end,
// and a reload reads every colour. `PASS name: …` / `FAIL name: …`, then `PASS n/n` (../../shared/js/verdict.js).
// The browser profile stays in the temp folder (paint-…).
const http = require('http'), path = require('path');
const { PAINT, serve, profileDir, sleep, waitWrites } = require('./lib.js');
const V = require('../../shared/js/verdict.js')();

const COL = 6;
// what is lost, for which cells; one hung request each holds one of HTTP/1.1's six connections
const LOSE = { 'image closed': [30, 100, 170, 240], 'image hung': [57, 197], 'document closed': [84, 154, 224, 294] };
const FINE = [40, 110, 180, 250, 320, 390];

(async () => {
  const srv = await serve(process.argv[2] || path.join(PAINT, 'site')), up = new URL(srv.base), lost = {}, answered = new Set();
  const proxy = http.createServer((q, r) => {
    const [, k, what] = q.url.match(/^\/c\/(\d+)\/(d|w)\b/) || [];
    const kase = k && Object.keys(LOSE).find(n => LOSE[n].includes(+k) && n.startsWith(what === 'd' ? 'image' : 'document'));
    if (kase) lost[k] = lost[k] || { t: Date.now(), n: 0 };
    const fallback = what === 'w' && q.url.endsWith('?2');      // (d/<v>.png?2 is a write like any other)
    if (kase === 'image hung' ? !lost[k].n : kase && Date.now() - lost[k].t < 5000 && !fallback) {
      lost[k].n++;
      if (kase !== 'image hung') q.socket.destroy();
      return;
    }
    if (what === 'd') answered.add(+k);
    http.get({ host: up.hostname, port: up.port, path: q.url, headers: q.headers }, a => { r.writeHead(a.statusCode, a.headers); a.pipe(r); })
      .on('error', () => r.destroy());
  });
  await new Promise(ok => proxy.listen(0, 'localhost', ok));
  const url = `http://localhost:${proxy.address().port}/`, prof = await profileDir();
  try {
    const c = await prof.ctx({ viewport: { width: 700, height: 760 } }), pg = c.pages()[0] || await c.newPage();
    let last = Date.now(); pg.on('request', () => { last = Date.now(); });
    // quiet: the reads and their retry are over, or the writes would wait behind thousands of them
    const quiet = async () => { while (Date.now() - last < 4000) await sleep(200); };
    await pg.goto(url, { timeout: 120000 }); await quiet();

    const all = Object.values(LOSE).flat().concat(FINE);
    await pg.click(`label[for=pc${COL}]`);
    for (const k of all) {
      const b = await pg.locator('.c').nth(k).boundingBox();
      await pg.mouse.click(b.x + b.width / 2, b.y + b.height / 2);
    }
    await pg.mouse.move(2, 2);
    // look, then see what the proxy had answered by then: a cell shown as saved must have had an answer
    let pending = all, early = 0; const t0 = Date.now(), lies = new Set();
    do {
      ({ pending } = await waitWrites(pg, all, 0));
      for (const k of all) if (!pending.includes(k) && !answered.has(k)) lies.add(k);
      early = early || pending.length;
      await sleep(250);
    } while (pending.length && Date.now() - t0 < 120000);
    V.ok('requests lost', Object.values(LOSE).flat().every(k => lost[k] && lost[k].n), `of ${Object.keys(lost).length} cells among ${all.length}`);
    V.ok('no spinner covered before its write was answered', !lies.size, `${early} still spinning at first` + (lies.size ? `, covered too early: ${[...lies].join(' ')}` : ''));
    V.ok('every write saved', !pending.length, `${all.length - pending.length} of ${all.length}, ${((Date.now() - t0) / 1000).toFixed(1)} s after the last click` + (pending.length ? `, still saving: ${pending.join(' ')}` : ''));

    await sleep(500); await pg.reload({ timeout: 120000 });
    // Until every cell reads back, 90 s at most (a write that was lost never does). One look isn't enough: Chrome now and
    // then refuses a few hundred of the reads (net::ERR_INSUFFICIENT_RESOURCES, 15 neighbouring cells once), and the
    // page reads those cells again seconds after its load event (docs/ARCHITECTURE.md#retry).
    const read = () => pg.evaluate(() => [...document.querySelectorAll('.px')].map(e => +getComputedStyle(e).getPropertyValue('--rv')));
    let got = await read();
    for (const t = Date.now(); all.some(k => got[k] !== COL) && Date.now() - t < 90000; got = await read()) await sleep(500);
    for (const [n, ks] of Object.entries({ ...LOSE, 'nothing lost': FINE })) {
      const bad = ks.filter(k => got[k] !== COL);
      V.ok(`after a reload: ${n}`, !bad.length, `${ks.length - bad.length} of ${ks.length} cells read back` + (bad.length ? ` (cell ${bad[0]}: ${got[bad[0]]})` : ''));
    }
    await c.close();
  } finally { proxy.close(); srv.stop(); }
})().then(V.done, V.crash);
