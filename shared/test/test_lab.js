// node shared/test/test_lab.js — the device lab (shared/js/labserver.js, lab.js, labdevice.js's worker) without a browser, ~5 s:
// a device here is that worker's own code in a sandbox, on a connection the test can break. What it serves and to whom, what
// happens to a command when an answer gets lost, a device goes, comes back or is loaded again, who has a device when, and a tool run on every
// device. In real browsers: lab_browsers.js. No verdict depends on how fast this machine is: a limit is there to end a hang, and the
// server's (goneMs) is longer than the device's silences (pollMs) by more than it forgives itself. Prints the failures and `PASS n/n` (verdict.js).
const fs = require('fs'), os = require('os'), path = require('path'), vm = require('vm'), http = require('http'), { spawn } = require('child_process');
const V = require('../js/verdict.js')({ quiet: true });
const JS = path.join(__dirname, '..', 'js'), TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'lab-')), ROOT = path.join(TMP, 'repo');
process.env.LAB_FILE = path.join(TMP, 'lab.json');
const { start } = require('../js/labserver.js'), L = require('../js/lab.js');
const sleep = ms => new Promise(r => setTimeout(r, ms)), put = (f, s) => { fs.mkdirSync(path.dirname(path.join(ROOT, f)), { recursive: true }); fs.writeFileSync(path.join(ROOT, f), s); };
const fails = p => p.then(() => null, e => e.message), until = async f => { for (let i = 0; i < 500 && !f(); i++) await sleep(20); return f(); };

// a device: the worker of labdevice.js, its page played by `page` (an evaluate runs in the sandbox). net(url) may throw: no way to the
// server; lose(url, status): the request arrived, its answer doesn't
function device(S, name, engine = 'chromium') {
  const D = { net: () => {}, lose: () => false, ran: [], state: null, stop: false }, ctl = new AbortController();
  const fetch2 = async (u, o = {}) => { if (D.stop) return new Promise(() => {}); D.net(u); const r = await fetch(new URL(u, S.open), { ...o, signal: AbortSignal.any([ctl.signal, ...(o.signal ? [o.signal] : [])]) }); if (D.lose(u, r.status)) { await r.text(); throw new Error('lost'); } return r; };
  const box = vm.createContext({ fetch: fetch2, setTimeout, performance, AbortSignal, JSON, Math, Promise, Error, postMessage: m => page(m) });
  const page = async m => {
    if (m.state) { D.state = m.state; D.id = m.id || D.id; } if (m.ping) box.onmessage({ data: { pong: 1 } });
    if (!m.cmd) return; const c = m.cmd; D.ran.push(c.op); let o = {};
    try { if (c.op === 'eval') { const v = await vm.runInContext(c.fn ? `(${c.src})` : c.src, box)(...JSON.parse(c.args, L.dec)); o = { ok: v }; } else if (c.op === 'goto') o = { ok: { said: [], width: 9, height: 9 } }; } catch (e) { o = { error: { message: e.message } }; }
    box.onmessage({ data: { done: c.n, body: JSON.stringify(o, L.enc) } });
  };
  vm.runInContext(fs.readFileSync(path.join(JS, 'labdevice.js'), 'utf8'), box);
  const uid = 'u' + name; D.load = () => box.onmessage({ data: { me: { uid, session: 's' + Math.random(), info: { name, engine, version: '1' } } } });
  D.end = () => { D.stop = true; ctl.abort(); }; D.load(); return D;
}
const get = (S, p, o = {}) => new Promise(ok => { const u = new URL(S.url); http.get({ host: u.hostname, port: u.port, path: p, agent: false, ...o }, r => { let t = ''; r.on('data', c => t += c); r.on('end', () => ok({ code: r.statusCode, text: t })); }).on('error', () => ok({ code: 0 })); });

(async () => {
  put('css-physics/out/a.html', '<p>a page'); put('css-physics/out/a/s.css', 'p{}'); put('css-physics/out/a.log', 'x'); put('css-physics/out/.hidden.html', 'x'); put('css-physics/src/gen3d.html', 'source'); put('secret.html', 'x');
  put('.claude/worktrees/w1/css-fps/out/b.html', 'b'); put('.auberon/worktrees/m/css-physics/out/c.html', 'the user\'s'); fs.symlinkSync(path.join(ROOT, 'secret.html'), path.join(ROOT, 'css-physics/out/link.html'));
  const log = [], opts = { root: ROOT, port: 0, goneMs: 1500, pollMs: 200, log: s => log.push(s) }; let S = await start(opts);

  // ---- who gets what
  const T = `/${S.token}/`, code = async p => (await get(S, p)).code;
  V.ok('a built page is served, and its parts', (await get(S, T + 'p/css-physics/out/a.html')).text === '<p>a page' && await code(T + 'p/css-physics/out/a/s.css') === 200 && await code(T + 'p/.claude/worktrees/w1/css-fps/out/b.html') === 200);
  for (const [n, p] of Object.entries({ 'a source file': 'css-physics/src/gen3d.html', 'a log': 'css-physics/out/a.log', 'a dot file': 'css-physics/out/.hidden.html', 'the root': 'secret.html', 'a way up': 'css-physics/out/../../secret.html', 'an encoded way up': 'css-physics/out/..%2f..%2fsecret.html', 'a link out': 'css-physics/out/link.html', ".auberon's": '.auberon/worktrees/m/css-physics/out/c.html', 'a folder': 'css-physics/out/a' }))
    V.ok(`not served: ${n}`, await code(T + 'p/' + p) === 404, await code(T + 'p/' + p));
  V.ok('nothing without the token', (await Promise.all(['/', '/wrong/', '/wrong/p/css-physics/out/a.html', `/${S.token.slice(0, -1)}/`, '/p/css-physics/out/a.html'].map(code))).every(c => c === 404));
  V.ok('no commands without the key, nor with the token for one', await code('/ctl/devices') === 404 && (await get(S, '/ctl/devices', { headers: { 'x-lab-key': S.token } })).code === 404 && (await get(S, '/ctl/devices', { headers: { 'x-lab-key': S.key } })).code === 200);
  V.ok("the state file is this user's alone", (fs.statSync(process.env.LAB_FILE).mode & 0o77) === 0);
  V.ok('a request it cannot read leaves it running', await code(T + 'p/%') === 400 && await code(T) === 200);
  V.ok('it listens on 127.0.0.1', S.url.startsWith('http://127.0.0.1:'));

  // ---- a device and its commands
  V.ok('no device: says what to do', /no device is connected: open http/.test(await fails(L.launch({ device: 1 }))));
  const A = device(S, 'Alpha 1'), B = device(S, 'Beta 2', 'webkit'); await until(() => A.id && B.id && S.devices.length === 2);
  let b = await L.launch({ device: A.id }), p = await b.newPage({ viewport: { width: 9, height: 9 } });
  await p.goto(path.join(ROOT, 'css-physics/out/a.html'));
  V.ok('goto refuses what is not a built page, by name', /css-physics\/src\/x.html: not a built page\. The lab serves/.test(await fails(p.goto(path.join(ROOT, 'css-physics/src/x.html')))));
  const v = await p.evaluate(a => [a.x, -a.y, a.z], { x: NaN, y: Infinity, z: [1, -0] });
  V.ok('an evaluate: its argument and result, NaN and -0 too', Number.isNaN(v[0]) && v[1] === -Infinity && Object.is(v[2][1], -0), JSON.stringify(v));
  V.ok("its error is the page's", /page\.evaluate: .*no such thing/.test(await fails(p.evaluate(() => { throw new Error('no such thing'); }))));
  for (const [n, f] of Object.entries({ 'mouse.move': () => p.mouse.move(1, 2), 'keyboard.down': () => p.keyboard.down('a'), click: () => p.click('b'), 'touchscreen.tap': () => p.touchscreen.tap(1, 1) })) { const m = await fails(f()); V.ok(`refused, saying why: ${n}`, m && m.includes(`page.${n}: a page can't make real input`), m); }
  const cdp = await p.context().newCDPSession(p);      // (opened by some tools in any case; refused is what it's asked)
  V.ok('refused: screenshot, CDP', /picture of itself/.test(await fails(p.screenshot())) && /CDP\.send: there's no DevTools connection/.test(await fails(cdp.send('Tracing.start'))));
  V.ok('one page at a time', /one page at a time/.test(await fails(b.newPage())));

  // ---- a bad connection
  const count = () => p.evaluate(() => { globalThis.n = (globalThis.n || 0) + 1; return globalThis.n; }), n0 = await count(); let k = 0;
  A.lose = (u, s) => u.startsWith('next') && s === 200 && k++ < 3; const n1 = await count();
  V.ok('a command that got lost on its way three times is sent again, and runs once', n1 === n0 + 1 && k === 4, `${n1 - n0} runs, sent ${k} times`);
  k = 0; A.lose = u => u.startsWith('done') && k++ < 2; const n2 = await count();
  V.ok('a result whose receipt got lost is posted again and counted once', n2 === n1 + 1 && await until(() => k > 2), `${n2 - n1}, ${k}`);
  A.lose = () => false; A.net = () => { throw new Error('no network'); }; const slow = count(); await sleep(400); A.net = () => {};
  V.ok('off for less than the limit: the command waits and runs', await slow === n2 + 1);
  const busy = p.evaluate(() => new Promise(r => setTimeout(r, 2200, 'done'))); V.ok('a command longer than the limit, the device answering meanwhile', await busy === 'done');
  A.net = () => { throw new Error('no network'); }; let t0 = Date.now(); const m = await fails(p.evaluate(() => new Promise(() => {})));
  V.ok('a device that vanishes fails what it ran, soon', /Alpha 1\) went away: nothing heard from it/.test(m) && Date.now() - t0 < 20000, `${m} (${Date.now() - t0} ms)`);
  V.ok('... and what comes after, at once', /went away/.test(await fails(p.evaluate(() => 1)))); A.net = () => {};
  V.ok('... until it is back', await until(() => S.show()[0].gone === null) && await p.evaluate(() => 7) === 7);
  const lost = fails(p.evaluate(() => new Promise(() => {}))); await sleep(100); A.load(); V.ok("a device loaded again fails what it ran, and is still the same one", /loaded the lab's page again/.test(await lost) && S.devices.length === 2 && (await until(() => A.state === 'on')) && await p.evaluate(() => 8) === 8, await lost);

  // ---- two devices, two tools
  // (each waits for a word that comes only once the other has answered: one after the other, neither would end)
  const b2 = await L.launch({ device: B.id }), p2 = await b2.newPage(), held = p => p.evaluate(() => new Promise(r => { globalThis.go = r; })), go = (p, v) => p.evaluate(v => { globalThis.go(v); return v; }, v);
  const ha = held(p), hb = held(p2), said = [await go(p2, 'b'), await go(p, 'a')]; V.ok('two devices at once, and two commands on one', (await Promise.all([ha, hb, ...said])).join() === 'a,b,b,a');
  let got = false; const second = L.launch({ device: A.id }).then(b => { got = true; return b; }); await sleep(200); const early = got; await b.close(); const b3 = await second;
  V.ok('a second tool waits until the first is done', !early && got && b.isConnected() === false && b3.isConnected()); await b3.close(); await b2.close();
  V.ok('the page goes when its tool does', await until(() => A.ran.at(-1) === 'blank' || A.ran.at(-1) === 'note') && A.ran.includes('blank'));
  const tool = path.join(TMP, 'tool.js'); fs.writeFileSync(tool, `const L=require(${JSON.stringify(path.join(JS, 'lab.js'))}),V=require(${JSON.stringify(path.join(JS, 'verdict.js'))})();
    (async()=>{const b=await L.launch(),p=await b.newPage();if(process.argv[2]==='hang'){console.log('hanging');await p.evaluate(()=>new Promise(()=>{}))}
    V.ok('engine',L.engine()===process.argv[2]||process.argv[2]==='any',L.engine());V.ok('two',await p.evaluate(()=>2)===2);await b.close();V.done()})().catch(V.crash);`);
  const run = (arg, env = {}) => { const k = spawn(process.execPath, [tool, arg], { env: { ...process.env, ...env }, stdio: ['ignore', 'pipe', 'pipe'] }); let out = ''; k.stdout.on('data', c => out += c); k.stderr.on('data', c => out += c); return { k, text: () => out, end: new Promise(ok => k.on('close', code => ok({ code, out }))) }; };
  const h = run('hang', { LAB_DEVICE: 'alpha' }); await until(() => h.text().includes('hanging')); const inUse = S.show()[0].by; h.k.kill('SIGKILL');
  V.ok("a killed tool's device is free again", /^tool\.js hang$/.test(inUse) && await until(() => S.show()[0].by === null), inUse);
  let r = await run('any').end; V.ok('a tool runs on every device, a line each', r.code === 0 && /PASS Alpha 1: PASS 2\/2\nPASS Beta 2: PASS 2\/2\nPASS 2\/2\n$/.test(r.out), r.out);
  r = await run('webkit').end; V.ok('... and one that fails on one of them fails', r.code === 1 && /FAIL Alpha 1: FAIL 1 of 2: engine\nPASS Beta 2: PASS 2\/2\nFAIL 1 of 2: Alpha 1\n$/.test(r.out), r.out);
  r = await run('any', { LAB_AT_ONCE: '1' }).end; V.ok('... or all at once', r.code === 0 && /\[1\] PASS 2\/2/.test(r.out) && /\[2\] PASS 2\/2/.test(r.out), r.out);
  r = await run('webkit', { LAB_DEVICE: 'beta' }).end; V.ok('LAB_DEVICE: that one, its output alone', r.code === 0 && /^PASS engine: webkit\nPASS two\nPASS 2\/2\n$/.test(r.out), r.out);
  V.ok('LAB_DEVICE: none such', /no device "gamma" here: 1 Alpha 1, 2 Beta 2/.test(await fails(L.devices('gamma'))));

  // (on the server's list until it has missed it for goneMs: a tool that took it would wait for it in vain)
  const G = device(S, 'Gamma 3'); await until(() => G.id && G.state === 'on'); const was = (await L.devices()).length; G.end();
  V.ok('a device that was just killed is not given to a tool', was === 3 && (await L.devices()).map(d => d.name).join() === 'Alpha 1,Beta 2', S.show().map(d => `${d.name}: ${d.gone}`).join());

  // ---- the server starts again: the same URL, and the devices find it
  const url = S.open, port = S.port; await S.close(); V.ok('the server gone: says so', /no device lab is running: run `make lab`/.test(await fails(L.devices())));
  S = await start({ ...opts, port }); V.ok('started again it has the same URL, another key, and its devices back', S.open === url && await until(() => S.devices.length === 2), `${S.open} ${S.devices.length}`);
  const b4 = await L.launch({ device: (await L.devices('alpha'))[0].id }); V.ok('... that run what they are told', await (await b4.newPage()).evaluate(() => 9) === 9); await b4.close();
  A.end(); B.end(); await S.close();
  const N = await start({ ...opts, fresh: true }); V.ok('NEW=1: another token', N.open !== url && N.token.length >= 12); await N.close();

  // ---- someone's touches, judged (../android/page.js follows): a recording at 60 frames a second of a finger that lands at 100 ms, goes right at 1 px a
  // frame and lifts at 600; the page shows it from the next frame on. Then the same with one thing wrong each
  const { follows } = require('../android/page.js'), P = [{ is: id => id === 'pA', at: [50, 50] }], rec = (show, extra = []) => {
    const log = [[100, 'touchstart', [[1, 'pA', 60, 50]], true, 98]], s = []; for (let k = 1; k <= 29; k++) log.push([100 + k * 17, 'touchmove', [[1, 'pA', 60 + k, 50]], true, 98 + k * 17]);
    log.push([600, 'touchend', [[1, 'pA', 89, 50]], true, 599], ...extra); log.sort((a, b) => a[0] - b[0]);
    for (let n = 0; n < 60; n++) { const t = n * 17, k = Math.floor((t - 100) / 17); s.push([t + 1, show(t, k), t]); } return { log, s, fps: 59 }; };
  const right = (t, k) => t > 100 && t < 617 ? [10 + Math.min(k, 29), 0] : null, bad = (name, r) => V.ok(`follows: ${name}`, !follows(r, P).ok, follows(r, P).say);
  V.ok('follows', follows(rec(right), P).ok, follows(rec(right), P).say); bad('6 frames behind', rec((t, k) => right(t - 102, k - 6))); bad('stays on after the lift', rec((t, k) => t > 100 ? [10 + Math.min(Math.max(k, 0), 29), 0] : null));
  bad('never on', rec(() => null)); bad('2 px off', rec((t, k) => { const v = right(t, k); return v && [v[0] + 2, 0]; })); bad('on for a finger elsewhere', { ...rec(right), log: rec(right).log.map(e => [e[0], e[1], [[1, 'other', ...e[2][0].slice(2)]], e[3], e[4]]) });
  const two = L.tally(rec(right, [[300, 'touchstart', [[2, 'pB', 9, 9]], true, 299], [400, 'touchcancel', [[2, 'pB', 9, 9]], true, 399]])); V.ok('tally', two.most === 2 && two.n('touchcancel') === 1 && two.n('touchmove') === 29 && two.rate === 59 && two.late[0] === 2, JSON.stringify(two));

  // ---- the QR code (the picture was read back with OpenCV when it was written, 2026-12-23: versions 1, 3, 5 and 6)
  const { qr } = require('../js/labqr.js'), hash = s => require('crypto').createHash('sha1').update(qr(s).map(r => r.map(Number).join('')).join('\n')).digest('hex').slice(0, 10);
  V.ok('qr', hash('http://my-mac.local:8771/AbCdEfGhIjKl/') === '89ee5205ba' && hash('z'.repeat(134)) === '5eb6f1da89' && /too long/.test(await fails((async () => qr('z'.repeat(135)))())), hash('http://my-mac.local:8771/AbCdEfGhIjKl/') + ' ' + hash('z'.repeat(134)));
  fs.rmSync(TMP, { recursive: true });
})().then(V.done, V.crash);
