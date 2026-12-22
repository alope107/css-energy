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

// The writer document showing for cell k, or undefined: /c/<k>/w, or its fallback /c/<k>/w?2 if that one failed.
async function writerOf(pg, k) {
  for (const f of pg.mainFrame().childFrames())
    if (!f.isDetached() && /\/w(\?2)?$/.test(f.url()) && f.url().includes(`/c/${k}/`) && await (await f.frameElement()).isVisible()) return f;
}

// Waits until every cell in `cells` is saved -> {pending, s}. A cell is saved once its writer's square covers the
// page's spinner: it is 0 px wide until the write (or a retry of it) has loaded. A load that failed doesn't count,
// though the document lists it with an end time like the others.
async function waitWrites(pg, cells, tmax = 60) {
  const t0 = Date.now();
  let pending = [...cells];
  for (;;) {
    const left = [];
    for (const k of pending) {
      const f = await writerOf(pg, k);
      if (!f || !await f.evaluate(() => { const b = document.querySelector('b'); return !!b && b.offsetWidth > 0; }).catch(() => false)) left.push(k);
    }
    pending = left;
    if (!pending.length || Date.now() - t0 > tmax * 1000) return { pending, s: (Date.now() - t0) / 1000 };
    await sleep(250);
  }
}

module.exports = { PAINT, B, serve, profileDir, sleep, writerOf, waitWrites };
