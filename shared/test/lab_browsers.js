// node shared/test/lab_browsers.js [case,…] — the device lab with real browsers standing in for devices: headless Chromium, Firefox and
// WebKit (`make lab-check` at the repo root, ~40 s; the protocol alone, without a browser: test_lab.js).
//   connect  each opens the lab's URL and says what it is
//   page     … opens a built page, its stylesheet linked, in a frame of the size asked for, and runs functions in it
//   lan      … opens the lab at this machine's network address, over plain http: what a phone on the Wi-Fi gets (no secure context)
//   two      two devices at once: both draw frames at the same time, for two tools
//   wifi     the connection drops for 2 s while a function runs (a relay between the browser and the server cuts it): it ends all the same
//   killed   a browser is killed half way: its tool hears so within the limit, the other device's goes on and passes
//   closed   … its tab is closed: at once. Opened again, it's a device again
//   reload   … its page is loaded again: at once, and it's the same device after
//   lost     a page whose stylesheet never comes is an error that names it
//   ask      a person (here: touches over CDP, Chromium) is shown what to do; two fingers' touches come back as they were, and every frame
// Nothing here is timed but how long a hang may last. Prints PASS/FAIL lines (verdict.js).
//   node shared/test/lab_browsers.js stand chromium webkit     stand-ins for the lab that is running (`make lab`), until Ctrl-C: to try
//                                                              BROWSER=lab without a phone. `phone`: Chromium with a phone's screen
const fs = require('fs'), os = require('os'), path = require('path'), net = require('net');
const { launchers } = require('../../css-physics/tools/lib/physics.js'), { PHONE, fingers } = require('../js/touch.js');
const L = require('../js/lab.js'), sleep = ms => new Promise(r => setTimeout(r, ms));
const open = async (kind, url, ctx = kind === 'phone' ? PHONE : { viewport: { width: 800, height: 700 } }) => { const b = await launchers[kind === 'phone' ? 'chromium' : kind](), c = await b.newContext(ctx), p = await c.newPage(); await p.goto(url); return { b, p, kind }; };

if (process.argv[2] === 'stand') (async () => {
  const url = L.state().open, all = []; for (const k of process.argv.slice(3)) all.push(await open(k, url));
  console.log(`${all.map(x => x.kind).join(', ')}: open on ${url}`); for (const s of ['SIGINT', 'SIGTERM']) process.on(s, async () => { for (const x of all) await x.b.close().catch(() => {}); process.exit(0); });
  setInterval(() => {}, 1e6);
})().catch(e => { console.error(e.message); process.exit(1); });
else (async () => {
  const V = require('../js/verdict.js')(), only = process.argv[2] ? process.argv[2].split(',') : null, want = n => !only || only.includes(n);
  const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'labb-')), ROOT = path.join(TMP, 'repo'), out = path.join(ROOT, 'css-physics/out'), GONE = 4000;
  process.env.LAB_FILE = path.join(TMP, 'lab.json'); fs.mkdirSync(out, { recursive: true });
  fs.writeFileSync(path.join(out, 'a.html'), '<!doctype html><meta name="viewport" content="width=device-width"><link rel="stylesheet" href="a.css"><title>a</title><div id="box" class="pad"></div>');
  fs.writeFileSync(path.join(out, 'a.css'), 'body{margin:0}.pad{width:50vw;height:300px;touch-action:none;background:#8ac;animation:go 1s linear infinite}@keyframes go{to{opacity:.5}}');
  fs.writeFileSync(path.join(out, 'lost.html'), '<!doctype html><link rel="stylesheet" href="nowhere.css"><p>x');
  const S = await require('../js/labserver.js').start({ root: ROOT, port: 0, goneMs: GONE });
  // the way there, which can be cut: every connection ends, and none is taken until it's mended
  const socks = new Set(); let cut = false;
  const relay = net.createServer(a => { if (cut) return a.destroy(); const b = net.connect(S.port, '127.0.0.1'); for (const [x, y] of [[a, b], [b, a]]) { socks.add(x); x.pipe(y); x.on('error', () => {}); x.on('close', () => { socks.delete(x); y.destroy(); }); } });
  await new Promise(ok => relay.listen(0, '127.0.0.1', ok));
  const url = `http://localhost:${relay.address().port}/${S.token}/`, A = path.join(out, 'a.html'), fails = p => p.then(() => null, e => e.message), KINDS = ['chromium', 'firefox', 'webkit'];
  const until = async f => { for (const t = Date.now(); Date.now() - t < 30000;) { const v = await f(); if (v) return v; await sleep(50); } return null; };
  const seen = async (k, n) => until(() => S.show().filter(d => d.engine === k && !d.gone)[n || 0]);
  // a device's page, open for a tool
  const use = async (d, file = A, viewport = { width: 1000, height: 600 }) => { const b = await L.launch({ device: d.id }), p = await b.newPage({ viewport }); await p.goto(file); return { b, p }; };
  const D = {}; for (const k of KINDS) D[k] = await open(k, url);
  const forever = p => p.evaluate(() => new Promise(() => {}));

  for (const k of KINDS) {
    const d = await seen(k); if (want('connect')) V.ok(`connect ${k}`, d && d.hz > 0 && d.window === '800x700' && d.gpu && d.ua, d && `${d.name}: ${d.screen}, ${d.hz} Hz, ${d.gpu}`);
    if (!want('page') || !d) continue;
    const { b, p } = await use(d), r = await p.evaluate(async a => { await new Promise(r => setTimeout(r, 30)); const e = document.getElementById('box'); return [innerWidth, innerHeight, getComputedStyle(e).width, document.title, a.x, [NaN, -0], (await new Promise(requestAnimationFrame)) > 0]; }, { x: Infinity });
    const err = await fails(p.evaluate(() => document.getElementById('none').id)), box = await p.locator('#box').boundingBox();
    V.ok(`page ${k}`, r[0] === 1000 && r[1] === 600 && r[2] === '500px' && r[3] === 'a' && r[4] === Infinity && Number.isNaN(r[5][0]) && Object.is(r[5][1], -0) && r[6] && /TypeError/.test(err) && box.width === 500,
      `a frame of ${r[0]}x${r[1]} drawn at ${p.view.scale}, its linked stylesheet applied (${r[2]}); an error: ${err.slice(0, 80)}`);
    await b.close(); V.ok(`page ${k} gone`, await until(() => D[k].p.evaluate(() => !document.querySelector('iframe') && getComputedStyle(document.querySelector('main')).visibility === 'visible')), "the lab's own page is back when the tool is done");
  }
  const ip = Object.values(os.networkInterfaces()).flat().find(i => i.family === 'IPv4' && !i.internal);
  if (want('lan') && ip) {
    const file = process.env.LAB_FILE; process.env.LAB_FILE = path.join(TMP, 'lan.json'); const S2 = await require('../js/labserver.js').start({ root: ROOT, port: 0, host: '0.0.0.0' });
    for (const k of KINDS) {
      const o = await open(k, `http://${ip.address}:${S2.port}/${S2.token}/`), d = await until(() => S2.show().find(d => d.engine === k && !d.gone)), u = d && await use(d), r = u && await u.p.evaluate(() => [isSecureContext, getComputedStyle(document.getElementById('box')).width]);
      V.ok(`lan ${k}`, r && r[0] === false && r[1] === '500px', r ? `not a secure context, and it ran the page all the same` : 'it never connected'); if (u) await u.b.close(); await o.b.close();
    }
    await S2.close(); process.env.LAB_FILE = file;
  }
  if (want('two')) {
    // (each counts its frames until both have drawn 30 since both began: one after the other, that would never be)
    const [a, b] = await Promise.all(['chromium', 'firefox'].map(async k => use(await seen(k)))), count = x => x.p.evaluate(() => { window.n = 0; (function f() { window.n++; requestAnimationFrame(f); })(); }), n = x => x.p.evaluate(() => window.n);
    await Promise.all([count(a), count(b)]); const at = await Promise.all([n(a), n(b)]), got = await until(async () => { const v = await Promise.all([n(a), n(b)]); return v[0] > at[0] + 30 && v[1] > at[1] + 30 && v; });
    V.ok('two', got, got ? `Chromium drew ${got[0]} frames and Firefox ${got[1]} at the same time` : 'one stood still'); await a.b.close(); await b.b.close();
  }
  if (want('wifi')) for (const k of KINDS) {
    const { b, p } = await use(await seen(k)), run = p.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now(); (function f() { n++; performance.now() - t0 < 3000 ? requestAnimationFrame(f) : r(n); })(); }));
    await sleep(500); cut = true; for (const s of socks) s.destroy(); await sleep(2000); const shown = await D[k].p.evaluate(() => document.documentElement.dataset.state); cut = false;
    const n = await run.catch(e => e.message); V.ok(`wifi ${k}`, n > 0 && shown === 'off' && await p.evaluate(() => 1) === 1, `2 s without a connection: the function ended (${n} frames), and the next one ran`); await b.close();
  }
  if (want('killed')) {
    const a = await use(await seen('webkit')), b = await use(await seen('chromium')), t0 = Date.now(), dies = fails(forever(a.p)), lives = b.p.evaluate(ms => new Promise(r => setTimeout(r, ms, 'fine')), GONE + 2000);
    await sleep(300); const pid = D.webkit.b.process && D.webkit.b.process(); if (pid) pid.kill('SIGKILL'); else await D.webkit.b.close(); const why = await dies, t = Date.now() - t0;
    V.ok('killed', /went away: nothing heard from it for|closed the lab's page/.test(why) && t < GONE + 20000 && await lives === 'fine', `after ${(t / 1000).toFixed(1)} s: ${why}; the other device's function ended as if nothing were`); await a.b.close(); await b.b.close();
    V.ok('killed: not offered any more', (await L.devices()).every(d => d.engine !== 'webkit')); D.webkit = null;
  }
  if (want('closed')) for (const k of KINDS) {
    if (!D[k]) D[k] = await open(k, url); const a = await use(await seen(k)), dies = fails(forever(a.p)); await sleep(300); await D[k].p.close({ runBeforeUnload: false }); const why = await dies; await a.b.close();
    D[k].p = await D[k].b.contexts()[0].newPage(); await D[k].p.goto(url); const d = await seen(k), again = await use(d), v = await again.p.evaluate(() => innerWidth); await again.b.close();
    V.ok(`closed ${k}`, /closed the lab's page|went away/.test(why) && v === 1000, `${why}; opened again: device ${d.id}`);
  }
  if (want('reload')) for (const k of KINDS) {
    if (!D[k]) D[k] = await open(k, url); const d = await seen(k), a = await use(d), dies = fails(forever(a.p)); await sleep(300); await D[k].p.reload(); const why = await dies; await a.p.close(); const c = await a.b.newPage({ viewport: { width: 500, height: 400 } }); await seen(k); await c.goto(A);
    V.ok(`reload ${k}`, /loaded the lab's page again|closed the lab's page/.test(why) && (await seen(k)).id === d.id && await c.evaluate(() => innerWidth) === 500, `${why.slice(0, 90)}…; still device ${d.id}`); await a.b.close();
  }
  if (want('lost')) { const b = await L.launch({ device: (await seen('chromium')).id }), p = await b.newPage(), why = await fails(p.goto(path.join(out, 'lost.html'))); V.ok('lost', /lost nowhere\.css/.test(why), why); await b.close(); }
  if (want('ask')) {
    const ph = await open('phone', url), d = await until(() => S.show().find(d => d.coarse && !d.gone)), b = await L.launch({ device: d.id }), p = await b.newPage({ viewport: null }); await p.goto(A);
    const F = fingers(await ph.p.context().newCDPSession(ph.p)), r = p.ask('Two fingers on the blue box', { seconds: 2, read: id => { const c = getComputedStyle(document.getElementById(id)); return () => [+c.opacity]; }, arg: 'box' });
    await ph.p.locator('#go').click(); await until(() => ph.p.evaluate(() => document.documentElement.classList.contains('do')));
    await F.down(1, [50, 100]); await sleep(100); await F.down(2, [120, 100]); for (let i = 1; i <= 10; i++) { await F.to(1, [50, 100 + 5 * i]); await F.to(2, [120, 100 + 8 * i]); } await F.lift(1); await sleep(100); await F.lift(2);
    const q = await r, k = q.log.map(e => e[1]).filter(e => e !== 'touchmove').join(' '), last = q.log.filter(e => e[1] === 'touchmove').flatMap(e => e[2]).filter(c => c[0] === q.log[0][2][0][0]).pop();
    V.ok('ask', k === 'touchstart touchstart touchend touchend' && q.log[0][2][0][1] === 'box' && Math.abs(last[3] - 150) < 1 && q.s.length > 10 && new Set(q.s.map(x => x[1])).size > 5 && p.view.width === PHONE.viewport.width && /2 landings, up to 2 at once, \d+ moves/.test(L.touches(q)),
      `${L.touches(q)}; ${q.s.length} frames, the box's opacity read in each; the page ${p.view.width}x${p.view.height} @${p.view.dpr}`);
    V.ok('ask: over', await ph.p.evaluate(() => getComputedStyle(document.getElementById('ask')).display) === 'none'); await b.close(); await ph.b.close();
  }
  for (const k of KINDS) if (D[k]) await D[k].b.close().catch(() => {});
  relay.close(); await S.close(); fs.rmSync(TMP, { recursive: true }); V.done();
})().catch(e => { console.log(`FAIL harness: ${e && e.stack || e}`); process.exit(2); });
