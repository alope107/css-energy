// lib.js — harness helpers for paint/tools (harness only: the pages never run script).
//
// Dictionaries need a real HTTP origin (localhost is a secure context) and a persistent profile (the
// tests restart the browser), so the tools start serve.js themselves and launch a persistent context.
// Launcher: shared/js/browser.js, profile `physics` (npm `playwright`, CHROME=/path, `--no-sandbox`).
const fs = require('fs'), os = require('os'), path = require('path'), net = require('net');
const { spawn } = require('child_process');
const B = require('../../shared/js/browser.js').profile('physics');

const PAINT = path.join(__dirname, '..');

// A port free on both loopbacks: serve.js listens on 127.0.0.1 and ::1, and a port free on one can be taken on the other.
const listen = (port, host) => new Promise((ok, bad) => { const s = net.createServer().listen(port, host, () => ok(s)); s.on('error', bad); });
async function freePort() {
  for (;;) {
    const a = await listen(0, '127.0.0.1'), { port } = a.address();
    const b = await listen(port, '::1').catch(e => e.code === 'EADDRINUSE' ? null : 'no IPv6');
    await new Promise(ok => a.close(ok)); if (b && b.close) await new Promise(ok => b.close(ok));
    if (b) return port;
  }
}

// serve(siteDir, ...extra serve.js flags) -> { base, stop() }
async function serve(site, ...flags) {
  for (let left = 5; ; left--) {
    const port = await freePort(); let err = '';
    const proc = spawn(process.execPath, [path.join(PAINT, 'serve.js'), site, String(port), ...flags],
      { stdio: ['ignore', 'pipe', 'pipe'] });
    proc.stderr.on('data', d => { err += d; });
    const code = await new Promise(ok => { proc.stdout.once('data', () => ok(null)); proc.once('close', c => ok(c ?? 'killed')); });
    if (code === null) { proc.stderr.on('data', d => process.stderr.write(d)); return { base: `http://localhost:${port}`, stop: () => proc.kill() }; }
    // (another program can take the port between the look and the listen: another port, then)
    if (!/EADDRINUSE/.test(err) || !left) throw new Error(`serve.js exited (${code}): ${err}`);
  }
}

// A persistent profile in a fresh temp dir; ctx() opens (or reopens, after close) a browser on it.
async function profileDir() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'paint-'));
  const ctx = (opts = {}) => B.launchPersistentContext(dir, opts);      // (CHROME, else Playwright's, else the image's)
  return { dir, ctx, remove: () => fs.rmSync(dir, { recursive: true, force: true }) };
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

// The writer documents showing for cell k: /c/<k>/w, or its fallback /c/<k>/w?2 if that one failed; the next writers' have
// ?3 to ?6. Usually one; two once the first has hung and the page has moved on to the next (build.py HANG).
async function writersOf(pg, k) {
  const all = [];
  for (const f of pg.mainFrame().childFrames())
    if (!f.isDetached() && f.url().includes(`/c/${k}/w`) && await (await f.frameElement()).isVisible()) all.push(f);
  return all;
}
const writerOf = async (pg, k) => (await writersOf(pg, k)).pop();

// Waits until every cell in `cells` is saved -> {pending, s}. A cell is saved once its writer's square covers the
// page's spinner: it is 0 px wide until the write (or a retry of it) has loaded. A load that failed doesn't count,
// though the document lists it with an end time like the others.
async function waitWrites(pg, cells, tmax = 60) {
  const t0 = Date.now(), covers = f => f.evaluate(() => { const b = document.querySelector('b'); return !!b && b.offsetWidth > 0; }).catch(() => false);
  let pending = [...cells];
  for (;;) {
    const left = [];
    for (const k of pending) if (!(await Promise.all((await writersOf(pg, k)).map(covers))).includes(true)) left.push(k);
    pending = left;
    if (!pending.length || Date.now() - t0 > tmax * 1000) return { pending, s: (Date.now() - t0) / 1000 };
    await sleep(250);
  }
}

module.exports = { PAINT, B, serve, profileDir, sleep, writerOf, waitWrites };

// A throwaway certificate for localhost, signed by itself -> { key, cert (PEM), args }: `args` are the browser flags that trust it,
// by its key (--ignore-certificate-errors turns caching off, and dictionaries with it). Node makes keys, not certificates, so this
// writes the DER out: a tag, the length, the contents.
function certificate() {
  const { createHash, generateKeyPairSync, randomBytes, sign } = require('crypto');
  const der = (tag, ...parts) => { const b = Buffer.concat(parts.map(p => Buffer.from(p))), n = b.length;
    return Buffer.concat([Buffer.from([tag, ...(n < 128 ? [n] : n < 256 ? [0x81, n] : [0x82, n >> 8, n & 255])]), b]); };
  const oid = hex => der(6, Buffer.from(hex, 'hex')), day = d => der(23, new Date(Date.now() + d * 864e5).toISOString().replace(/^..|[-:T]|\..*/g, '') + 'Z');
  const { privateKey, publicKey } = generateKeyPairSync('ec', { namedCurve: 'P-256' }), spki = publicKey.export({ type: 'spki', format: 'der' });
  const ecdsa = der(48, oid('2a8648ce3d040302')), name = der(48, der(49, der(48, oid('550403'), der(12, 'localhost'))));            // ecdsa-with-SHA256; CN=localhost
  const san = der(163, der(48, der(48, oid('551d11'), der(4, der(48, der(130, 'localhost'))))));                                        // subjectAltName, DNS:localhost
  const tbs = der(48, der(160, der(2, [2])), der(2, [1], randomBytes(8)), ecdsa, name, der(48, day(-1), day(2)), name, spki, san);
  const crt = der(48, tbs, ecdsa, der(3, [0], sign('sha256', tbs, privateKey))), hash = createHash('sha256').update(spki).digest('base64');
  return { key: privateKey.export({ type: 'pkcs8', format: 'pem' }), args: [`--ignore-certificate-errors-spki-list=${hash}`],
    cert: `-----BEGIN CERTIFICATE-----\n${crt.toString('base64').replace(/.{64}/g, '$&\n')}\n-----END CERTIFICATE-----\n` };
}

// The site over HTTP/2, as Cloudflare serves it -> { base, args, stop() }; ctx() takes args as its extraArgs. A load takes a
// quarter of the time it does over HTTP/1.1, where each of the 7,000 reads that fail costs its connection.
async function serveH2(site, ...flags) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'paint-cert-')), { key, cert, args } = certificate(), file = f => path.join(dir, f);
  fs.writeFileSync(file('key.pem'), key); fs.writeFileSync(file('cert.pem'), cert);
  const srv = await serve(site, '--cert', file('cert.pem'), '--key', file('key.pem'), ...flags);
  return { base: srv.base.replace('http:', 'https:'), args, stop: () => { srv.stop(); fs.rmSync(dir, { recursive: true, force: true }); } };
}

// The page with its first n rows of cells only: what one cell does doesn't depend on the others, and every row is 384 reads,
// twice. For a harness that serves the page itself; the CSS, the cells and what is around them are the site's.
function firstRows(html, n) {
  const [head, ...rows] = html.split(/(?=<div class=(?:r|"r r\d+") style="--rr:\d+">)/), end = row => row.lastIndexOf('</object>');
  if (rows.length <= n || end(rows[0]) < 0) throw new Error(`firstRows: not the page's markup, or no more than ${n} rows (${rows.length})`);
  return head + rows.slice(0, n).join('') + rows.at(-1).slice(end(rows.at(-1)) + rows[0].length - end(rows[0]));      // (what follows the last row)
}

// Runs the clock of the page's transitions and animations, and of its writers', `rate` times as fast: for the waits of 3 to
// 120 s before it asks again. Not while cells are being painted: a cell counts slots by that clock, 5 ms each at rate 8.
async function clockRate(cdp, rate) { await cdp.send('Animation.enable'); await cdp.send('Animation.setPlaybackRate', { playbackRate: rate }); }

// readsOver(pg), called before the page loads, returns a function that resolves once the page has read every cell: no request
// open or begun for 800 ms, nor in three frames more (between two waves of reads there is a frame or two: build.py GATES).
function readsOver(pg) {
  let open = 0, last = Date.now();
  const more = () => { open++; last = Date.now(); }, less = () => { open--; last = Date.now(); };
  pg.on('request', more); pg.on('requestfinished', less); pg.on('requestfailed', less);
  const frames = n => pg.evaluate(n => new Promise(done => { const f = () => n-- ? requestAnimationFrame(f) : done(); f(); }), n);
  return async (tmax = 120) => {
    for (const t = Date.now(); ; await sleep(100)) {
      if (Date.now() - t > tmax * 1000) throw new Error(`the page's reads aren't over after ${tmax} s (${open} requests open)`);
      if (open > 0 || Date.now() - last < 800) continue;
      const was = last; await frames(3); if (last === was) break;
    }
    pg.off('request', more); pg.off('requestfinished', less); pg.off('requestfailed', less);
  };
}
Object.assign(module.exports, { writersOf, certificate, serveH2, firstRows, clockRate, readsOver });
