// lib.js — harness helpers for paint/tools (harness only: the pages never run script).
//
// Dictionaries need a real HTTP origin (localhost is a secure context) and a persistent profile (the
// tests restart the browser), so the tools start serve.js themselves and launch a persistent context.
// Launcher: shared/js/browser.js, profile `physics` (npm `playwright`, CHROME=/path, `--no-sandbox`).
const fs = require('fs'), os = require('os'), path = require('path'), net = require('net');
const { spawn } = require('child_process');
const B = require('../../shared/js/browser.js').profile('physics');

const PAINT = path.join(__dirname, '..');

const freePort = () => new Promise((ok, bad) => {
  const s = net.createServer().listen(0, 'localhost', () => { const { port } = s.address(); s.close(() => ok(port)); });
  s.on('error', bad);
});

// serve(siteDir, ...extra serve.js flags) -> { base, stop() }
async function serve(site, ...flags) {
  const port = await freePort();
  const proc = spawn(process.execPath, [path.join(PAINT, 'serve.js'), site, String(port), ...flags],
    { stdio: ['ignore', 'pipe', 'inherit'] });
  await new Promise((ok, bad) => {
    proc.stdout.once('data', ok);
    proc.once('exit', c => bad(new Error(`serve.js exited (${c})`)));
  });
  return { base: `http://localhost:${port}`, stop: () => proc.kill() };
}

// A persistent profile in a fresh temp dir; ctx() opens (or reopens, after close) a browser on it.
async function profileDir() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'paint-'));
  const ctx = (opts = {}) => B.launchPersistentContext(dir, opts);      // (CHROME, else Playwright's, else the image's)
  return { dir, ctx, remove: () => fs.rmSync(dir, { recursive: true, force: true }) };
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

// The cells among `cells` whose writer hasn't finished the write its size asks for (the cell's spinner still shows):
// each shown writer /c/<k>/w reads (colour, slot) from its viewport and loads d/<colour>.png?<slot>. Per cell:
// {k, ask: 'colour.png?slot', last: the last file it loaded}.
async function pendingWrites(pg, cells, CELL = 22) {
  const out = [];
  for (const k of cells) {
    let w = { done: false };
    for (const f of pg.mainFrame().childFrames()) {
      if (f.isDetached() || !f.url().endsWith(`/c/${k}/w`) || !(await (await f.frameElement()).isVisible())) continue;
      w = await f.evaluate(C => { const ask = `${innerWidth - C}.png?${innerHeight - C}`;
        const got = performance.getEntriesByType('resource').filter(e => e.responseEnd > 0 && e.name.includes('/d/'))
          .sort((a, b) => a.responseEnd - b.responseEnd).map(e => e.name.replace(/.*\/d\//, ''));
        return { done: got.includes(ask), ask, last: got[got.length - 1] }; }, CELL);
      break;
    }
    if (!w.done) out.push({ k, ask: w.ask, last: w.last });
  }
  return out;
}

// Waits until every cell in `cells` is saved -> {pending, repeats, s}. A change can move a cell on by two slots of one
// colour, and now and then (about 1 test run in 20, on a busy machine) the second is never loaded: the colour is stored, but
// its spinner stays. Such a cell counts as saved once it has asked for the colour it last stored for 5 s, so nothing
// else is on its way; it is returned in `repeats`.
async function waitWrites(pg, cells, CELL, tmax = 60) {
  const t0 = Date.now(), since = {};
  for (;;) {
    const now = Date.now(), left = await pendingWrites(pg, cells, CELL), colour = u => u && u.split('.')[0];
    for (const { k, ask, last } of left) if (!since[k] || since[k].key !== ask + last) since[k] = { key: ask + last, t: now };
    const repeats = left.filter(w => w.last && colour(w.ask) === colour(w.last) && now - since[w.k].t >= 5000).map(w => w.k);
    const pending = left.map(w => w.k).filter(k => !repeats.includes(k));
    if (!pending.length || now - t0 > tmax * 1000) return { pending, repeats, s: (now - t0) / 1000 };
    await sleep(250);
  }
}

module.exports = { PAINT, B, serve, profileDir, sleep, waitWrites };
