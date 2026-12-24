// zoom.js — all 16 colours painted, saved and read back in a browser zoomed out to 25%, the zoom changed on the way (~15 s).
//
//   node tools/zoom.js [site] [zoom=0.25]
//
// A number that crosses as a length (the writer's size, a probe's width) is off by up to one device pixel, 4 px at 25%, the least
// zoom Chrome has (build.py UNIT). The canvas has its first four rows only (lib.js firstRows). Every cell is painted, each colour
// in 6 columns; the zoom changes right after the last paint, before that write is out, and again with everything saved, when the
// writers must ask for nothing more; the picture is read back at 25% and at 100%. The zoom is the browser's own (Ctrl and -),
// set by an extension made here: --force-device-scale-factor stops at 50%.
// `PASS name: …` / `FAIL name: …`, then `PASS n/n` (../../shared/js/verdict.js).
const fs = require('fs'), os = require('os'), path = require('path');
const { PAINT, serveH2, profileDir, sleep, waitWrites, firstRows, readsOver } = require('./lib.js');
const V = require('../../shared/js/verdict.js')();

const site = process.argv[2] || path.join(PAINT, 'site'), OUT = +process.argv[3] || 0.25, ROWS = 4, pct = z => Math.round(z * 100) + '%';

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'paint-zoom-')), dir = path.join(tmp, 'site'), ext = path.join(tmp, 'extension');
  fs.cpSync(site, dir, { recursive: true }); fs.writeFileSync(path.join(dir, 'index.html'), firstRows(fs.readFileSync(path.join(site, 'index.html'), 'utf8'), ROWS));
  fs.mkdirSync(ext); fs.writeFileSync(path.join(ext, 'manifest.json'), JSON.stringify({ manifest_version: 3, name: 'zoom', version: '1', background: { service_worker: 'zoom.js' } }));
  fs.writeFileSync(path.join(ext, 'zoom.js'), 'self.zoom = async z => { const [t] = await chrome.tabs.query({ active: true }); await chrome.tabs.setZoom(t.id, z); };');
  const srv = await serveH2(dir), prof = await profileDir(); let c, pg, extension;
  const load = async () => { const over = readsOver(pg); await pg.goto(srv.base + '/', { timeout: 120000 }); await over(); };
  // (the page's own ratio says when it is there; two frames more, for what the change sets off)
  const zoom = async z => { await extension.evaluate(z => self.zoom(z), z); await pg.waitForFunction(z => Math.abs(devicePixelRatio - z) < .01, z);
    await pg.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))); };
  try {
    c = await prof.ctx({ viewport: { width: 700, height: 760 }, extraArgs: [...srv.args, `--disable-extensions-except=${ext}`, `--load-extension=${ext}`] });
    extension = c.serviceWorkers()[0] || await c.waitForEvent('serviceworker', { timeout: 30000 }); pg = c.pages()[0] || await c.newPage();
    await load(); await zoom(OUT);
    const asked = []; pg.on('request', r => { const m = r.url().match(/\/c\/(\d+)\/d\/(\d+)\.png/); if (m) asked.push([+m[1], +m[2]]); });
    const at = await pg.evaluate(() => [...document.querySelectorAll('.c')].map(e => { const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }));
    const cells = [...at.keys()], want = cells.map(k => (k * 7 + (k / 24 | 0)) % 16);
    for (let v = 0; v < 16; v++) { await pg.evaluate(v => document.querySelector('#pc' + v).click(), v);
      for (const k of cells) if (want[k] === v) { await pg.mouse.move(...at[k]); await pg.mouse.down(); await pg.mouse.up(); } }
    await zoom(0.9);
    const { pending } = await waitWrites(pg, cells, 60), others = () => asked.filter(([k, v]) => v !== want[k]).map(([k, v]) => `cell ${k}, painted ${want[k]}, asked for ${v}`);
    V.ok(`each cell's writer asks for its colour, painted at ${pct(OUT)}, then zoomed to 90%`, !others().length && !pending.length,
      `${cells.length} cells, ${asked.length} requests, ${others().length} for another colour, ${pending.length} cells not saved` + (others().length ? ` (${others()[0]})` : ''));
    const before = asked.length; for (const z of [0.33, 1.1, 0.67, OUT]) await zoom(z);
    V.ok('the zoom changed with everything saved: nothing asked for', asked.length === before, `${asked.length - before} requests at 33%, 110%, 67% and ${pct(OUT)}` + (others().length ? ` (${others().at(-1)})` : ''));
    await sleep(500);                       // (tools/e2e.js: a colour can be read a little after its write is complete)
    for (const z of [OUT, 1]) { await zoom(z); await load(); const got = await pg.evaluate(() => [...document.querySelectorAll('.px')].map(e => +getComputedStyle(e).getPropertyValue('--rv'))), bad = cells.filter(k => got[k] !== want[k]);
      V.ok(`reads back at ${pct(z)}`, !bad.length, `${cells.length - bad.length} of ${cells.length} cells` + (bad.length ? ` (cell ${bad[0]}: ${got[bad[0]]}, not ${want[bad[0]]})` : '')); }
  } finally { await c?.close().catch(() => {}); srv.stop(); prof.remove(); fs.rmSync(tmp, { recursive: true, force: true }); }
})().then(V.done, V.crash);
