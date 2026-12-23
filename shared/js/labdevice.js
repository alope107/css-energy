// labdevice.js — what a device of the lab runs (harness only; labserver.js serves it, labpage.html loads it). Two parts in one file:
//   the worker  talks to the server: it goes on while the page's thread is busy drawing a heavy frame, so the server can tell a
//               busy device from a gone one, and its requests take nothing from the page being measured;
//   the page    does what it's told: load a built page in a frame, run a function in it, ask the person who holds the phone.
'use strict';
const sleep = ms => new Promise(r => setTimeout(r, ms));

if (typeof document === 'undefined') {
  let me, id, hub, ack = 0, got = 0, pollMs = 20000, visible = true, ping = 0;     // ack: the last command here; got: the last one passed on
  const post = (p, b, ms = 15000) => fetch(p, { method: 'POST', body: b, signal: AbortSignal.timeout(ms) });
  const as = more => `d=${id}&s=${me.session}${more}`;
  // say who this is, until the server answers. (It may be another one than before, started again: its numbers start again too)
  let joining = null;
  const join = () => (joining = joining || (async () => {
    for (;;) {
      try {
        const r = await post('hello', JSON.stringify({ ...me, info: { ...me.info, visible } }));
        if (r.ok) { const h = await r.json(); if (h.hub !== hub) { hub = h.hub; got = 0; } ({ id, ack, pollMs } = h); postMessage({ state: 'on', id }); break; }
        if (r.status === 409) return close();     // (the page is closing: this worker's last breath)
        postMessage({ state: r.status === 404 ? 'moved' : 'off' });
      } catch (e) { postMessage({ state: 'off' }); }
      await sleep(1500);
    }
    joining = null;
  })());
  const listen = async () => {
    for (let on = true; ;) {
      try {
        const r = await fetch(`next?${as(`&ack=${ack}`)}`, { cache: 'no-store', signal: AbortSignal.timeout(pollMs + 15000) });     // (a connection can die without a word)
        if (r.status === 410) { await join(); on = true; continue; }
        if (!r.ok) throw new Error(r.status);
        if (r.status === 200) for (const c of await r.json()) { ack = Math.max(ack, c.n); if (c.n > got) { got = c.n; postMessage({ cmd: c }); } }
        if (!on) { on = true; postMessage({ state: 'on', id }); }
      } catch (e) { if (on) { on = false; postMessage({ state: 'off' }); } await sleep(700); }
    }
  };
  const alive = async () => {
    for (;;) {
      await sleep(4000);
      const busy = ping ? Math.round(performance.now() - ping) : 0; if (!ping) { ping = performance.now(); postMessage({ ping: 1 }); }
      try { if ((await post(`alive?${as('')}`, JSON.stringify({ visible, busy }))).status === 410) await join(); } catch (e) {}
    }
  };
  // a result, until the server has it (410: a server that never asked for it)
  const done = async (n, b) => { for (;;) { try { await post(`done?${as(`&n=${n}`)}`, b, 120000); return; } catch (e) { await sleep(700); } } };
  onmessage = async ({ data: m }) => {
    if (m.pong) ping = 0;
    if (m.visible !== undefined) { visible = m.visible; if (id) post(`alive?${as('')}`, JSON.stringify({ visible })).catch(() => {}); }
    if (m.done) done(m.done, m.body);
    if (m.me) { me = m.me; await join(); listen(); alive(); }
  };
} else {
  const $ = q => document.getElementById(q), html = document.documentElement;
  let id = null, frame = null, view = null; const leaving = new Set();     // leaving: what waits in the frame's page, to end with it

  // what crosses the wire that JSON has no word for (lab.js has the same two)
  const enc = function (k, v) { return typeof v === 'number' && (!Number.isFinite(v) || Object.is(v, -0)) ? { $lab: Object.is(v, -0) ? '-0' : String(v) } : v === undefined && Array.isArray(this) ? { $lab: 'undefined' } : typeof v === 'bigint' ? String(v) : v; };
  const dec = (k, v) => v && typeof v === 'object' && typeof v.$lab === 'string' ? (v.$lab === 'undefined' ? undefined : +v.$lab) : v;

  // ---- the frame. The page's size is the one the tool asked for, scaled down to fit the screen; else the screen's own.
  // (Nothing here may change how the page takes a finger: no touch-action, no listener that isn't passive)
  const fit = () => {
    if (!frame) return null;
    const W = view.width || innerWidth, H = view.height || innerHeight, k = Math.min(1, innerWidth / W, innerHeight / H);
    frame.style.cssText = `width:${W}px;height:${H}px;${k < 1 ? `transform:scale(${k})` : ''}`;
    return { width: W, height: H, scale: k, dpr: devicePixelRatio };
  };
  const leave = why => { for (const no of leaving) no(new Error(why)); leaving.clear(); if (frame) frame.remove(); frame = null; };
  // until the frame's page has loaded: null, or what went wrong. (As safari.js's: through a forwarded port a load can stop half way, or end
  // with a stylesheet missing and the load event as if nothing were)
  const loaded = f => new Promise(ok => {
    let last = -1, since = performance.now();
    const end = why => { clearInterval(t); ok(why); };
    f.onload = () => { const lost = [...f.contentDocument.querySelectorAll('link[rel=stylesheet]')].filter(l => { try { return !l.sheet || !l.sheet.cssRules.length; } catch (e) { return true; } });
      end(lost.length ? `lost ${lost.map(l => l.getAttribute('href')).join(', ')}` : null); };
    const t = setInterval(() => { let n = 0; try { n = f.contentDocument.getElementsByTagName('*').length + f.contentWindow.performance.getEntriesByType('resource').length; } catch (e) {}
      if (n !== last) { last = n; since = performance.now(); } else if (performance.now() - since > 15000) end(`stopped at ${n} elements`); }, 250);
  });

  const ops = {
    async goto({ path, width, height }) {
      view = { width, height }; html.className = 'run';
      for (let k = 1, said = []; ; k++) {
        leave('the page was left: the tool opened another');
        const f = frame = document.createElement('iframe'); f.src = 'p/' + path.split('/').map(encodeURIComponent).join('/'); const size = fit(); $('stage').append(f);
        const why = await loaded(f); if (frame !== f) throw new Error('the page was left while it loaded');
        if (!why) return { ...size, tries: k, said };
        said.push(why); if (k === 4) throw new Error(`${path} didn't load in ${k} tries: ${said.join('; ')}`);
      }
    },
    // a function (or an expression) in the page's own world: its document, its window, its clock. A promise is waited for
    async eval({ src, fn, args }) {
      if (!frame) throw new Error("no page is open in the lab's frame");
      const w = frame.contentWindow; let no; const left = new Promise((_, f) => leaving.add(no = f));
      try {
        let v = w.eval(fn ? `(${src})` : src); if (typeof v === 'function') v = v.apply(null, w.JSON.parse(args || '[]', dec));
        return await Promise.race([v, left]);
      } finally { leaving.delete(no); }
    },
    size: m => { view = m; return fit(); },
    blank() { leave('the tool closed the page'); html.className = ''; $('now').textContent = ''; },
    note({ text }) { $('now').textContent = `Running: ${text}`; },
    // the person at the device: shown what to do; from their tap on Start until `seconds` after the first finger landed (or after Start,
    // for `wait` s, if none does) every touch event is recorded as the page was told it, and every frame, with what read() says of it.
    // The format is shared/android/page.js's, whose verdicts then apply:
    //   log: [[time, event, [[finger, target's id, x, y, radius], …], cancelable, the event's own time], …]     s: [[time, ...read(), the frame's own time], …]
    async ask({ say, seconds = 8, wait = 120, read, args }) {
      if (!frame) throw new Error("no page is open in the lab's frame");
      const w = frame.contentWindow, log = [], s = [], now = () => w.performance.now(); let no; const left = new Promise((_, f) => leaving.add(no = f));
      const TYPES = ['touchstart', 'touchmove', 'touchend', 'touchcancel', 'pointercancel', 'contextmenu', 'mousedown', 'mousemove', 'mouseup'];
      const on = e => { const t = now(), P = x => [x.identifier || 0, x.target.id || '', x.clientX, x.clientY, Math.round((x.radiusX || 0) * 10) / 10];
        log.push([t, e.type, e.changedTouches ? [...e.changedTouches].map(P) : e.type.startsWith('mouse') ? [P({ target: e.target, clientX: e.clientX, clientY: e.clientY })] : [], e.cancelable, e.timeStamp]); };
      const sheet = (cls, text) => { html.className = `run ${cls}`; $('say').textContent = text; };
      try {
        sheet('ask', say);
        const go = await Promise.race([new Promise(ok => { $('go').onclick = () => ok(true); setTimeout(ok, wait * 1000, false); }), left]);
        if (!go) throw new Error(`nobody tapped Start within ${wait} s`);
        sheet('do', say);
        const reads = read ? w.eval(`(${read})`).apply(null, w.JSON.parse(args || '[]', dec)) : null; let live = true, first = null; const t0 = now();
        for (const t of TYPES) w.addEventListener(t, on, { capture: true, passive: true });
        const f = ra => { if (!live) return; s.push([now(), ...(reads ? reads() : []), ra]); w.requestAnimationFrame(f); }; w.requestAnimationFrame(f);
        const over = async () => { for (;;) { await sleep(100); if (first === null) first = (log.find(e => /start|down/.test(e[1])) || [null])[0];
          if (first !== null ? now() - first > seconds * 1000 : now() - t0 > wait * 1000) return; } };
        try { await Promise.race([over(), left]); } finally { live = false; for (const t of TYPES) w.removeEventListener(t, on, { capture: true }); }
        return { s, log, fps: s.length > 1 ? (s.length - 1) / (s[s.length - 1][0] - s[0][0]) * 1000 : 0, dpr: devicePixelRatio, first };
      } finally { leaving.delete(no); $('go').onclick = null; html.className = 'run'; }
    },
  };

  // ---- what this device is
  const describe = async () => {
    const ua = navigator.userAgent, v = re => (ua.match(re) || [])[1], n = navigator, fingers = n.maxTouchPoints || 0;
    const ios = /iPhone|iPad|iPod/.test(ua) || /Macintosh/.test(ua) && fingers > 1;     // (an iPad says Macintosh; every browser there is WebKit)
    const engine = ios ? 'webkit' : /Firefox\//.test(ua) ? 'firefox' : /Chrome\//.test(ua) ? 'chromium' : 'webkit';
    const [browser, version] = ua.match(/CriOS\/|FxiOS\//) ? [/CriOS/.test(ua) ? 'Chrome' : 'Firefox', v(/(?:CriOS|FxiOS)\/([\d.]+)/)]
      : engine === 'firefox' ? ['Firefox', v(/Firefox\/([\d.]+)/)] : engine === 'chromium' ? [/Edg/.test(ua) ? 'Edge' : 'Chrome', v(/Chrome\/([\d.]+)/)] : [/Safari/.test(ua) && (ios || /Mac/.test(ua)) ? 'Safari' : 'WebKit', v(/Version\/([\d.]+)/)];
    let ch = {}; try { ch = await n.userAgentData.getHighEntropyValues(['model', 'platformVersion', 'fullVersionList']); } catch (e) {}     // (Chrome, on https or localhost)
    const full = (ch.fullVersionList || []).map(b => b).find(b => /Chrom|Edge/.test(b.brand)), os = /iPhone/.test(ua) ? 'iPhone' : ios ? 'iPad' : /Android/.test(ua) ? 'Android' : /Mac/.test(ua) ? 'Mac' : /Windows/.test(ua) ? 'Windows' : /CrOS/.test(ua) ? 'ChromeOS' : 'Linux';
    let gpu = 'no WebGL';
    try { const gl = document.createElement('canvas').getContext('webgl'), x = gl.getExtension('WEBGL_debug_renderer_info'); gpu = String(gl.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : gl.RENDERER)); gl.getExtension('WEBGL_lose_context').loseContext(); } catch (e) {}
    // the screen's rate, as this page gets it: the median of 40 frames (an iPhone saving power says 30)
    const T = []; await Promise.race([new Promise(ok => requestAnimationFrame(function f(t) { T.push(t); T.length > 40 ? ok() : requestAnimationFrame(f); })), sleep(1500)]);
    const gaps = T.slice(1).map((t, i) => t - T[i]).sort((a, b) => a - b), hz = gaps.length > 4 ? Math.round(1000 / gaps[gaps.length >> 1]) : 0;
    const has = q => CSS.supports(q), name = new URLSearchParams(location.search).get('name');
    return { name: `${browser} ${(version || '?').split('.').slice(0, engine === 'webkit' ? 2 : 1).join('.')}${/Headless/.test(ua) ? ' (headless)' : ''} on ${name || ch.model || os}`, engine, version: full ? full.version : version || '', os: os + (ch.platformVersion && os !== 'Linux' ? ' ' + ch.platformVersion : ''), ua,
      screen: `${screen.width}x${screen.height} @${Math.round(devicePixelRatio * 1000) / 1000}`, window: `${innerWidth}x${innerHeight}`, gpu, hz, fingers, coarse: matchMedia('(pointer: coarse)').matches, cores: n.hardwareConcurrency || 0, secure: isSecureContext,
      ifs: has('width: if(style(--x: 1): 1px; else: 2px)'), timelines: has('animation-timeline: view()'), visible: document.visibilityState === 'visible' };
  };

  (async () => {
    let old; try { old = sessionStorage.lab; } catch (e) {}      // (the tab's own: the same device after a reload)
    const rnd = () => [...crypto.getRandomValues(new Uint8Array(9))].map(b => b.toString(36)).join('');
    const uid = old || rnd(); try { sessionStorage.lab = uid; } catch (e) {}
    const session = rnd(), info = await describe(), W = new Worker('device.js');
    const row = (k, v) => { const [a, b] = ['dt', 'dd'].map(t => document.createElement(t)); a.textContent = k; b.textContent = v; $('facts').append(a, b); };
    row('Screen', `${info.screen}, ${info.hz ? info.hz + ' frames a second' : 'no frames drawn yet'}`); row('Page', info.window.replace('x', ' × ') + ' px'); row('Graphics', info.gpu);
    if (info.hz && info.hz < 50) $('slow').hidden = false;
    $('name').textContent = info.name;
    W.onmessage = ({ data: m }) => {
      if (m.ping) W.postMessage({ pong: 1 });
      if (m.state) { if (m.id) id = m.id; html.dataset.state = m.state; $('id').textContent = id || ''; }
      if (m.cmd) { const { n, op, ...rest } = m.cmd, end = o => W.postMessage({ done: n, body: JSON.stringify(o, enc) });
        (async () => ops[op](rest))().then(v => end(v === undefined ? {} : { ok: v }), e => end({ error: { name: e && e.name || 'Error', message: String(e && e.message !== undefined ? e.message : e), stack: String(e && e.stack || '') } })); }
    };
    W.postMessage({ me: { uid, session, info } });

    // the screen: kept on where the browser lets a page do that (https or localhost only)
    const wake = async () => { let on = false; try { await navigator.wakeLock.request('screen'); on = true; } catch (e) {} $('sleepy').hidden = on || !info.coarse; };
    const seen = () => { const visible = document.visibilityState === 'visible'; W.postMessage({ visible }); if (visible) wake(); };
    document.addEventListener('visibilitychange', seen); wake();
    addEventListener('resize', fit);
    addEventListener('pagehide', () => { if (id) navigator.sendBeacon(`bye?d=${id}&s=${session}`); });
    addEventListener('pageshow', e => { if (e.persisted) location.reload(); });

    // built pages to try by hand, and (on a computer) the URL for a phone
    const list = async () => { try { for (const p of await (await fetch('pages')).json()) { const li = document.createElement('li'), a = document.createElement('a'); a.href = 'p/' + p.path.split('/').map(encodeURIComponent).join('/'); a.target = '_blank';
      const wt = p.path.match(/^\.claude\/worktrees\/([^/]+)\/(.*)/); a.textContent = wt ? wt[2] : p.path; li.append(a); if (wt) li.append(` (${wt[1]})`); $('pages').append(li); } } catch (e) {} };
    $('built').addEventListener('toggle', () => { if ($('built').open && !$('pages').children.length) list(); });
    if (!info.coarse) { $('phone').hidden = false; const show = () => { const h = $('host').value.trim().replace(/^https?:\/\//, '').replace(/[/:].*$/, ''); $('qr').replaceChildren(); if (!h) return;
        const url = `http://${h}:${location.port}${location.pathname}`; $('qr').innerHTML = qrSvg(url); const p = document.createElement('p'); p.textContent = url; $('qr').append(p); try { localStorage.labHost = h; } catch (e) {} };
      try { $('host').value = localStorage.labHost || ''; } catch (e) {} if (!/^(localhost|127\.|\[)/.test(location.hostname)) $('host').value = location.hostname; $('host').oninput = show; show(); }
  })();
}
