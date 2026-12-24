#!/usr/bin/env node
// labserver.js — the device lab's server (harness only): `make lab` at the repo root, shared/README.md#device-lab.
// One URL. Any browser that opens it (a phone, a Mac's Safari, a desktop Chrome on a real GPU) is a device from then on: the
// page (labpage.html, labdevice.js) loads built pages in a frame of its own origin, runs the tools' functions in it and sends
// back what they return. The tools' side is lab.js (BROWSER=lab). No WebDriver, no CDP, no socket: the device asks for its next
// command and waits for the answer (long polling), so it works in any browser and goes on after a phone slept or lost its Wi-Fi.
//
//   the device                                          the tools (lab.js)
//   GET  /<token>/          the page                    GET  /ctl/devices   who is here (?wake: and asks them for a sign of life)
//   POST /<token>/hello     here I am: what I am        POST /ctl/lease     a device to itself, for as long as this stays open
//   GET  /<token>/next      commands? (waits 20 s)      POST /ctl/run       one command, answered with the device's result
//   POST /<token>/done      a command's result
//   POST /<token>/alive     every 4 s, from a worker (it goes on while the page is busy); /bye: the page closes
//   GET  /<token>/p/<path>  a built page; /pages: which there are
//
// Security: whoever can give commands runs code in the page a device has open, so:
//   - it listens on 127.0.0.1 (HOST=0.0.0.0 to change that, for a container whose port is published);
//   - the URL holds a random token: without it every path is a 404. With it you can be a device and read built pages, no more;
//   - commands need another secret, the key, which only the state file has (0600: this user's tools);
//   - it serves build outputs only (BUILT below), no source, no dot file, nothing a link leads out to.
// The state file (LAB_FILE, default $TMPDIR/css-energy-lab.json) says where the server is. Its token is kept for the next start,
// so a phone's open page finds a restarted server by itself; NEW=1 makes a new one.
//
//   node shared/js/labserver.js        PORT (8771), HOST, AT=<this Mac's name on the network>: prints the phone's URL and its QR code
//   const S = await require('./labserver.js').start({port: 0, root, file, goneMs, pollMs, log});  …;  await S.close();      (tests)
//
// Delivery. Commands to a device are numbered; its next question says the last it has (`ack`), so one whose answer got lost on the
// way is sent again, and the device runs no number twice; a result is posted until it's taken. A device nothing was heard from for
// goneMs (30 s) is gone: what it was running fails then, at once if it said goodbye or its page was loaded again.
const http = require('http'), fs = require('fs'), path = require('path'), os = require('os'), zlib = require('zlib'), crypto = require('crypto');
const { pipeline } = require('stream');
const { TYPES } = require('./serve.js');

const FILE = () => process.env.LAB_FILE || path.join(os.tmpdir(), 'css-energy-lab.json');
const PORT = 8771;
// what is served, of the main checkout and of any worktree: the projects' build outputs, and in them only what a page is made of
const BUILT = /^(?:\.claude\/worktrees\/[\w.-]+\/)?(?:css-physics\/out|css-fps\/(?:out|dist)|js-minus-js\/(?:build|dist)|paint\/site)\/(?!\.|.*\/\.)[^\0]+$/;
const PARTS = new Set(['.html', '.xhtml', '.css', '.svg', '.png', '.jpg', '.ogg', '.mp3', '.wav', '.woff2']);
const DIRS = ['css-physics/out', 'css-fps/out', 'css-fps/dist', 'js-minus-js/build', 'js-minus-js/dist'];
const WHERE = 'css-physics/out, css-fps/out and dist, js-minus-js/build and dist, paint/site';
// the main checkout: it holds the worktrees' files too, so one server serves them all
const mainRoot = () => {
  const here = path.join(__dirname, '..', '..');
  try { return path.dirname(require('child_process').execFileSync('git', ['rev-parse', '--path-format=absolute', '--git-common-dir'],
    { cwd: here, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim()); } catch (e) { return here; }
};
const same = (a, b) => { const [x, y] = [a, b].map(s => crypto.createHash('sha256').update(String(s)).digest()); return crypto.timingSafeEqual(x, y); };
const secret = n => crypto.randomBytes(n).toString('base64url');

async function start({ root = mainRoot(), port = PORT, host = '127.0.0.1', file = FILE(), fresh = false, goneMs = 30000, pollMs = 20000, log = () => {} } = {}) {
  root = fs.realpathSync(root);
  let old = {}; try { old = JSON.parse(fs.readFileSync(file, 'utf8')); } catch (e) {}
  const token = !fresh && /^[\w-]{12,}$/.test(old.token || '') ? old.token : secret(9), key = secret(24), hub = secret(6);
  const devices = [], leases = new Map(); let ids = 0;
  const name = d => `device ${d.id} (${d.info.name})`;

  // ---- answers
  const send = (r, code, body = '', type = 'application/json') => {
    if (r.destroyed || r.headersSent) return;
    r.writeHead(code, { 'Content-Type': type, 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', 'Content-Length': Buffer.byteLength(body) });
    r.end(body);
  };
  const json = (r, code, o) => send(r, code, JSON.stringify(o));
  const body = (q, max) => new Promise((ok, no) => { const c = []; let n = 0;
    q.on('data', x => { n += x.length; if (n > max) { no(Object.assign(new Error('too large'), { code: 413 })); q.destroy(); } else c.push(x); });
    q.on('end', () => ok(Buffer.concat(c).toString('utf8'))); q.on('error', no); q.on('aborted', () => no(new Error('aborted'))); });

  // a built page (or a part of one), compressed: a page is 2-30 MB of CSS, a tenth of that gzipped, and a phone is on Wi-Fi
  const built = rel => { if (!BUILT.test(rel) || !PARTS.has(path.extname(rel))) return null;
    try { const f = fs.realpathSync(path.join(root, rel)); return BUILT.test(path.relative(root, f)) && fs.statSync(f).isFile() ? f : null; } catch (e) { return null; } };
  const page = (q, r, rel) => {
    const f = built(rel); if (!f) return send(r, 404, `not a built page: ${rel}\nThe lab serves ${WHERE}, of the main checkout and its worktrees.\n`, 'text/plain; charset=utf-8');
    const zip = /\bgzip\b/.test(q.headers['accept-encoding'] || '') && /\.(x?html|css|svg)$/.test(f);
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)], 'Cache-Control': 'no-store', ...(zip ? { 'Content-Encoding': 'gzip' } : { 'Content-Length': fs.statSync(f).size }) });
    pipeline(...[fs.createReadStream(f), zip && zlib.createGzip({ level: 1 }), r].filter(Boolean), () => {});
  };
  // the pages one can open by hand, newest first (a page's parts and the checks' own copies aren't)
  const pages = () => {
    const wt = path.join(root, '.claude', 'worktrees'), trees = ['', ...(fs.existsSync(wt) ? fs.readdirSync(wt).map(n => `.claude/worktrees/${n}/`) : [])];
    return trees.flatMap(t => DIRS.flatMap(d => { let l = []; try { l = fs.readdirSync(path.join(root, t, d)); } catch (e) {}
      return l.filter(f => /\.x?html$/.test(f) && !/^(_|smoke_|xcheck|grabtest)/.test(f)).map(f => ({ path: `${t}${d}/${f}`, t: fs.statSync(path.join(root, t, d, f)).mtimeMs })); }))
      .filter(p => built(p.path)).sort((a, b) => b.t - a.t).slice(0, 40);
  };

  // ---- devices
  // what a device was running ends with `why`
  const fail = (d, why) => { for (const c of d.pending.values()) { clearTimeout(c.timer); c.end(JSON.stringify({ error: { message: why } })); } d.pending.clear(); };
  const tell = (d, ev) => { if (d.lease) d.lease.res.write(JSON.stringify(ev) + '\n'); };
  const gone = (d, why) => { if (d.gone) return; d.gone = why; log(`${name(d)} ${why}`); tell(d, { ev: 'gone', why }); fail(d, `${name(d)} ${why}`); };
  const flush = d => {
    const w = d.waiter; if (!w) return;
    const out = [...d.pending.values()].filter(c => c.n > w.ack).map(c => c.cmd); if (!out.length) return;
    clearTimeout(w.timer); d.waiter = null; json(w.res, 200, out);
  };
  const push = (d, cmd, timer, end) => { const n = ++d.n; d.pending.set(n, { n, cmd: { n, ...cmd }, timer, end, op: cmd.op }); flush(d); return n; };
  const seen = (d, m = {}) => {
    d.seen = Date.now();
    if (d.gone) { d.gone = null; log(`${name(d)} is back`); tell(d, { ev: 'back' }); }
    if (typeof m.busy === 'number') d.busy = m.busy;
    if (m.visible !== undefined && m.visible !== d.visible) { d.visible = m.visible; tell(d, { ev: d.visible ? 'visible' : 'hidden' }); log(`${name(d)} is ${d.visible ? 'in front again' : 'hidden: its tab is behind, or the screen is off'}`); }
  };
  const free = l => { // the lease's tool is done (or died)
    if (!leases.delete(l.id)) return; const d = l.d; d.lease = null; fail(d, 'the tool let the device go');
    push(d, { op: 'blank' }, null, () => {}); log(`${name(d)}: ${l.who} is done (${((Date.now() - l.t0) / 1000).toFixed(0)} s)`); grant(d);
  };
  const grant = d => { while (!d.lease && d.line.length) { const l = d.line.shift(); if (l.res.destroyed) continue;
    d.lease = l; leases.set(l.id, l); l.t0 = Date.now(); log(`${name(d)}: ${l.who}`);
    l.res.write(JSON.stringify({ ev: 'granted', lease: l.id, device: show(d) }) + '\n'); push(d, { op: 'note', text: l.who }, null, () => {}); } };
  const show = d => ({ id: d.id, ...d.info, visible: d.visible, gone: d.gone, heard: Date.now() - d.seen, by: d.lease ? d.lease.who : null });

  const device = { // the device's own requests; `m` is the query
    async hello(q, r) {
      const { uid, session, info } = JSON.parse(await body(q, 1 << 16));
      if (typeof uid !== 'string' || typeof session !== 'string' || !info || typeof info !== 'object') return json(r, 400, 'bad hello');
      let d = devices.find(x => x.uid === uid); const isNew = !d; if (d && d.over === session) return json(r, 409, 'you said goodbye');
      if (!d) devices.push(d = { id: ++ids, uid, n: 0, pending: new Map(), line: [], lease: null, visible: true, gone: null });
      d.info = Object.fromEntries(Object.entries(info).slice(0, 40).map(([k, v]) => [String(k).slice(0, 40), typeof v === 'string' ? v.replace(/[\0-\x1f\x7f]/g, ' ').slice(0, 400) : typeof v === 'object' ? null : v]));
      d.info.name = d.info.name || 'a browser';
      // (loaded again: whatever ran in the old page is lost with it)
      if (d.session !== session) { d.session = session; fail(d, `${name(d)} loaded the lab's page again while the test ran (reloaded by hand, or its browser dropped the tab: out of memory?)`); }
      d.gone = null; seen(d, info); if (isNew) log(`${name(d)} connected: ${d.info.screen || ''}${d.info.gpu ? ', ' + d.info.gpu : ''}`);
      json(r, 200, { hub, id: d.id, ack: d.pending.size ? Math.min(...d.pending.keys()) - 1 : d.n, pollMs });
    },
    next(q, r, d, m) {
      seen(d);
      // (a second question: the first one's connection is dead, whatever this end thinks)
      if (d.waiter) { clearTimeout(d.waiter.timer); send(d.waiter.res, 204); }
      const w = d.waiter = { res: r, ack: +m.get('ack') || 0, timer: setTimeout(() => { if (d.waiter === w) { d.waiter = null; send(r, 204); } }, pollMs) };
      r.on('close', () => { if (d.waiter === w) { clearTimeout(w.timer); d.waiter = null; } });
      flush(d);
    },
    async done(q, r, d, m) {
      const b = await body(q, 1 << 28); seen(d); const c = d.pending.get(+m.get('n'));
      if (c) { d.pending.delete(c.n); clearTimeout(c.timer); c.end(b); }      // (else it came twice, or too late)
      json(r, 200, 'ok');
    },
    async alive(q, r, d) { let m = {}; try { m = JSON.parse(await body(q, 1 << 12)); } catch (e) {} seen(d, m); json(r, 200, 'ok'); },
    // (the last word of that page: what its worker sent before can arrive after it, and must not bring it back)
    bye(q, r, d) { q.resume(); json(r, 200, 'ok'); d.over = d.session; d.session = null; gone(d, "closed the lab's page"); },
  };

  const ctl = { // the tools' requests
    // (?wake: each device's waiting question is answered with nothing, so that it asks again at once: one that is still there is heard from)
    devices(q, r) {
      if (q.url.endsWith('?wake')) for (const d of devices) if (d.waiter) { const w = d.waiter; clearTimeout(w.timer); d.waiter = null; send(w.res, 204); }
      json(r, 200, { url: `${base}${token}/`, now: Date.now(), devices: devices.map(show) });
    },
    // a device for one tool at a time, for as long as it keeps this answer open: a tool that crashed or was killed lets go too
    async lease(q, r) {
      const { device: id, who } = JSON.parse(await body(q, 1 << 12)), d = devices.find(x => x.id === id && !x.gone);
      if (!d) return json(r, 404, `no device ${id} here`);
      r.writeHead(200, { 'Content-Type': 'application/x-ndjson', 'Cache-Control': 'no-store' });
      const l = { id: secret(9), d, res: r, who: String(who || 'a tool').slice(0, 200) };
      r.on('close', () => { d.line = d.line.filter(x => x !== l); free(l); });
      d.line.push(l); if (d.lease) r.write(JSON.stringify({ ev: 'waiting', for: d.lease.who }) + '\n');
      grant(d);
    },
    async run(q, r) {
      const { lease, cmd, timeout } = JSON.parse(await body(q, 1 << 28)), l = leases.get(lease);
      if (!l) return json(r, 410, 'no such lease');
      const d = l.d; if (d.gone) return json(r, 200, { error: { message: `${name(d)} ${d.gone}` } });
      if (cmd.op === 'goto' && !built(cmd.path)) return json(r, 200, { error: { message: `${cmd.path}: not a built page. The lab serves ${WHERE}, of the main checkout and its worktrees` } });
      let n = 0; const timer = setTimeout(() => { d.pending.delete(n);
        json(r, 200, { error: { message: `${name(d)}: no result after ${timeout / 1000} s (${cmd.op})${d.visible ? '' : ': its tab is hidden, where browsers draw no frames'}${d.busy > 5000 ? `; its page has been busy for ${(d.busy / 1000).toFixed(0)} s` : ''}` } }); }, timeout);
      n = push(d, cmd, timer, b => send(r, 200, b));
      r.on('close', () => { if (d.pending.has(n)) { clearTimeout(timer); d.pending.delete(n); } });
    },
  };

  const STATIC = { '': ['labpage.html', 'text/html; charset=utf-8'], 'device.js': ['labdevice.js', 'text/javascript'], 'qr.js': ['labqr.js', 'text/javascript'] };
  const handle = async (q, r) => {
    const u = new URL(q.url, 'http://lab'), at = u.pathname.split('/').slice(1);
    if (at[0] === 'ctl') { // (404 without the key, as for any path that isn't there)
      const f = Object.hasOwn(ctl, at[1]) && at.length === 2 && ctl[at[1]];
      return f && q.headers['x-lab-key'] && same(q.headers['x-lab-key'], key) && (q.method === 'POST' || at[1] === 'devices') ? f(q, r) : send(r, 404);
    }
    if (!same(at[0], token)) return send(r, 404);
    if (at.length === 1) { r.writeHead(302, { Location: `/${token}/` }); return r.end(); }
    const rest = at.slice(1).join('/');
    if (q.method === 'POST' && Object.hasOwn(device, rest)) {
      if (rest === 'hello') return device.hello(q, r);
      const d = devices.find(x => x.id === +u.searchParams.get('d') && x.session === u.searchParams.get('s')); if (!d) { q.resume(); return send(r, 410); }
      return device[rest](q, r, d, u.searchParams);
    }
    if (q.method !== 'GET' && q.method !== 'HEAD') return send(r, 405);
    if (rest === 'next') { const d = devices.find(x => x.id === +u.searchParams.get('d') && x.session === u.searchParams.get('s')); return d ? device.next(q, r, d, u.searchParams) : send(r, 410); }
    if (rest === 'pages') return json(r, 200, pages());
    if (at[1] === 'p') return page(q, r, decodeURIComponent(at.slice(2).join('/')));
    if (Object.hasOwn(STATIC, rest)) return send(r, 200, fs.readFileSync(path.join(__dirname, STATIC[rest][0]), 'utf8'), STATIC[rest][1]);
    send(r, 404);
  };
  const srv = http.createServer((q, r) => { r.on('error', () => {}); handle(q, r).catch(e => { if (!r.headersSent) send(r, e.code === 413 ? 413 : 400, 'bad request', 'text/plain'); else r.destroy(); }); });
  // (VS Code's port forwarding does badly with many short connections: keep them open, past the browsers' own limit)
  srv.keepAliveTimeout = 75000; srv.requestTimeout = 0;
  await new Promise((ok, no) => { srv.once('error', no); srv.listen(port, host, ok); });
  const local = host === '0.0.0.0' || host === '127.0.0.1' ? 'localhost' : host, base = `http://${local}:${srv.address().port}/`;
  // (devices not heard from: the check itself late (this process was stopped, the machine slept) says nothing about them)
  let last = Date.now(); const every = Math.min(1000, goneMs / 4);
  const watch = setInterval(() => { const now = Date.now(), late = now - last > every + goneMs / 2; last = now;
    for (const d of devices) if (late) d.seen = now; else if (!d.gone && now - d.seen > goneMs) gone(d, `went away: nothing heard from it for ${((now - d.seen) / 1000).toFixed(0)} s (asleep, out of reach, or its browser closed)`); }, every);
  const state = { url: `http://127.0.0.1:${srv.address().port}/`, open: `${base}${token}/`, token, key, pid: process.pid, root };
  fs.writeFileSync(file + '.tmp', JSON.stringify(state), { mode: 0o600 }); fs.renameSync(file + '.tmp', file);
  return { ...state, port: srv.address().port, devices, show: () => devices.map(show),
    close: () => new Promise(ok => { clearInterval(watch); for (const d of devices) { fail(d, "the lab's server stopped"); if (d.waiter) clearTimeout(d.waiter.timer); }
      // (the token stays for the next start; the rest says where this one was)
      try { if (JSON.parse(fs.readFileSync(file, 'utf8')).key === key) fs.writeFileSync(file, JSON.stringify({ token }), { mode: 0o600 }); } catch (e) {}
      srv.close(() => ok()); srv.closeAllConnections(); }) };
}

module.exports = { start, mainRoot, FILE, PORT, BUILT, WHERE };

if (require.main === module) (async () => {
  const port = +(process.env.PORT || PORT), host = process.env.HOST || '127.0.0.1', at = process.env.AT, stamp = () => new Date().toTimeString().slice(0, 8);
  // the phone's URL and its QR code (also for a lab that is running already)
  const phone = (port, token) => { const u = `http://${at.replace(/^https?:\/\//, '').replace(/[/:].*$/, '')}:${port}/${token}/`; return `  On a phone: ${u}\n${require('./labqr.js').text(u)}`; };
  let S; try { S = await start({ port, host, fresh: !!process.env.NEW, log: s => console.log(`${stamp()} ${s}`) }); }
  catch (e) {
    if (e.code !== 'EADDRINUSE') throw e;
    let old = {}; try { old = JSON.parse(fs.readFileSync(FILE(), 'utf8')); } catch (e) {}
    const up = old.pid && await fetch(`${old.url}ctl/devices`, { headers: { 'x-lab-key': old.key } }).then(r => r.ok, () => false);
    console.log(up ? `the lab is already running (pid ${old.pid}): ${old.open}${at ? '\n' + phone(new URL(old.open).port, old.token) : ''}` : `port ${port} is taken by something else: PORT=<another> make lab`); process.exit(up ? 0 : 1);
  }
  console.log(`device lab: ${S.open}\n  Open it in any browser: it's a test device from then on (this machine's or, through VS Code, the Mac's).`);
  if (at) console.log(phone(S.port, S.token));
  else console.log(`  A phone: make lab AT=<the Mac's name or address on the network> prints its URL and a QR code (shared/README.md#device-lab).`);
  if (host !== '127.0.0.1') console.log(`  Listening on ${host}: whoever has the URL can be a device and read the built pages; commands come from this user's tools only.`);
  console.log('  Then: BROWSER=lab <any evaluate-based tool>, or node shared/js/lab.js. Ctrl-C stops it.');
  for (const s of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(s, () => S.close().then(() => process.exit(0)));
})().catch(e => { console.error(e); process.exit(1); });
