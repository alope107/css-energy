// marionette.js — Firefox with real touches, behind the part of Playwright's Browser/Page API a touch check uses: newContext
// (viewport, deviceScaleFactor), newPage, goto, evaluate, locator().boundingBox() and tap(), addStyleTag, setViewportSize,
// screenshot, close, and a CDP session that knows Input.dispatchTouchEvent alone, for touch.js's fingers().
//
//   const M = require('../../shared/js/marionette.js');
//   const b = await M.launch({prefs: {…}});  const ctx = await b.newContext(PHONE), p = await ctx.newPage();
//   await p.goto(url);  const F = fingers(await ctx.newCDPSession(p));  await F.down(0, [x, y]);
//
// Playwright's Firefox can tap and nothing more: it has no way to move a finger, or to put down two. Here Firefox runs by itself,
// headless, and is driven through Marionette, its own remote protocol. A touch goes in at the window
// (nsIDOMWindowUtils.sendNativeTouchPoint), where a phone's would, and through APZ, the gesture code in the browser process, to
// the page. Any Firefox does, Playwright's included: FIREFOX=/path, or Playwright's own, or the devcontainer image's newest.
//
// Two things are made as on Android. The page has a coarse pointer (the ui.* prefs). And a finger that lies still for half a
// second keeps its touch: desktop Firefox opens a context menu there and cancels it, so the page's contextmenu is prevented.
// A context is a Firefox of its own (the device pixel ratio is a pref), kept for the next one with the same ratio.
//
// connect(port) is the protocol alone, for a Firefox that runs already: Firefox for Android's (../android/page.js).
const net = require('net'), fs = require('fs'), os = require('os'), path = require('path');
const { spawn } = require('child_process');
const { imageBrowser } = require('./browser.js');
const sleep = ms => new Promise(r => setTimeout(r, ms));

function executable() {
  if (process.env.FIREFOX) return process.env.FIREFOX;
  try {
    const own = require(require.resolve('playwright', { paths: [require.main.path, __dirname] })).firefox.executablePath();
    if (fs.existsSync(own)) return own;
  } catch (e) { /* no Playwright here */ }
  const f = imageBrowser('firefox');
  if (!f) throw new Error('marionette.js: no Firefox (set FIREFOX=/path/to/firefox)');
  return f;
}

const PREFS = {
  'marionette.port': 0,     // (any: it writes the one it took into the profile)
  'dom.w3c_touch_events.enabled': 1, 'ui.primaryPointerCapabilities': 1, 'ui.allPointerCapabilities': 1,     // 1: coarse
  'browser.shell.checkDefaultBrowser': false, 'browser.aboutwelcome.enabled': false, 'browser.startup.homepage_override.mstone': 'ignore',
  'browser.tabs.warnOnClose': false, 'app.update.disabledForTesting': true,
  'datareporting.policy.dataSubmissionEnabled': false, 'toolkit.telemetry.reportingpolicy.firstRun': false,
  'network.captive-portal-service.enabled': false, 'network.connectivity-service.enabled': false,
};

// one Firefox and its Marionette session (connect(), below)
async function start(dpr, prefs) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'css-energy-firefox-'));
  fs.writeFileSync(path.join(dir, 'user.js'), Object.entries({ ...PREFS, 'layout.css.devPixelsPerPx': String(dpr), ...prefs })
    .map(([k, v]) => `user_pref(${JSON.stringify(k)}, ${JSON.stringify(v)});`).join('\n'));
  // (the screen has room for a phone either way up)
  const side = String(Math.ceil(1300 * dpr));
  const proc = spawn(executable(), ['--marionette', '--remote-allow-system-access', '--headless', '--no-remote', '--profile', dir, 'about:blank'],
    { env: { ...process.env, HOME: dir, MOZ_REMOTE_ALLOW_SYSTEM_ACCESS: '1', MOZ_HEADLESS_WIDTH: side, MOZ_HEADLESS_HEIGHT: side }, stdio: ['ignore', 'pipe', 'pipe'] });
  let said = '', gone = null;
  for (const s of [proc.stdout, proc.stderr]) s.on('data', d => { said = (said + d).slice(-4000); });
  proc.on('exit', c => { gone = `Firefox exited (${c})\n${said}`; });
  const kill = () => { proc.kill('SIGKILL'); try { fs.rmSync(dir, { recursive: true, force: true }); } catch (e) { /* (still writing: close() waits) */ } };
  process.once('exit', kill);

  let M;
  for (let k = 0; !M; k++) {
    if (gone || k > 300) { kill(); throw new Error(gone || `marionette.js: Firefox didn't answer\n${said}`); }
    try {
      M = await connect(+fs.readFileSync(path.join(dir, 'MarionetteActivePort'), 'utf8'), () => gone);
    } catch (e) {
      if (!e.code) { kill(); throw e; }     // (no file yet, or nothing listens yet)
      await sleep(100);
    }
  }
  return {
    dpr, ...M,
    async close() {
      await Promise.race([M.send('Marionette:Quit', { flags: ['eForceQuit'] }).catch(() => {}), sleep(3000)]);
      M.disconnect(); kill(); process.removeListener('exit', kill);
      for (let k = 0; k < 20 && !gone; k++) await sleep(50);
      fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
    },
  };
}

// a session with the Firefox whose Marionette listens at a port of this machine: page(f, a) and chrome(f, a) evaluate a function in the
// page and in the browser's window. gone: why it went, if it did
async function connect(port, gone = () => null) {
  const sock = await new Promise((res, rej) => { const c = net.connect(port, '127.0.0.1', () => res(c)); c.on('error', rej); });
  // the protocol: <length>:<JSON>, [0, id, command, params] one way and [1, id, error, result] the other
  let buf = Buffer.alloc(0), id = 0;
  const waiting = new Map();
  sock.on('data', d => {
    buf = Buffer.concat([buf, d]);
    for (;;) {
      const c = buf.indexOf(58), n = c < 0 ? NaN : +buf.subarray(0, c).toString();
      if (!(buf.length >= c + 1 + n)) return;
      const m = JSON.parse(buf.subarray(c + 1, c + 1 + n).toString());
      buf = buf.subarray(c + 1 + n);
      if (!Array.isArray(m)) continue;     // (its greeting)
      const w = waiting.get(m[1]); waiting.delete(m[1]);
      if (w) m[2] ? w.rej(new Error(`Marionette: ${m[2].error}: ${m[2].message}`)) : w.res(m[3]);
    }
  });
  sock.on('close', () => { for (const w of waiting.values()) w.rej(new Error(gone() || 'Marionette: the connection closed')); waiting.clear(); });
  sock.on('error', () => {});
  const send = (cmd, params = {}) => new Promise((res, rej) => {
    waiting.set(++id, { res, rej });
    const m = Buffer.from(JSON.stringify([0, id, cmd, params]));
    sock.write(Buffer.concat([Buffer.from(`${m.length}:`), m]));
  });
  // one command after another: touches sent without waiting arrive in order, and none lands between a change of context and its script
  let last = Promise.resolve(), ctx = 'content';
  const inTurn = f => (last = last.then(f, f));
  const context = async c => { if (c !== ctx) { await send('Marionette:SetContext', { value: c }); ctx = c; } };
  const run = (c, script, args) => inTurn(async () => {
    await context(c);
    const { value } = await send('WebDriver:ExecuteAsyncScript', { script, args, sandbox: c === 'chrome' ? 'system' : null, newSandbox: false, scriptTimeout: 120000 });
    if (value.e) throw new Error(value.e);
    return value.v === undefined ? undefined : JSON.parse(value.v);
  });
  const src = (f, a) => `(async () => JSON.stringify(await (${f})(${a === undefined ? '' : JSON.stringify(a)})))()`;
  const DONE = ', done = arguments[arguments.length - 1]; %.then(v => done({v}), e => done({e: `${e}\\n${e && e.stack}`}))';
  await send('WebDriver:NewSession', { capabilities: { alwaysMatch: { acceptInsecureCerts: true } } });
  return {
    send,
    // (in the page's own scope, as Playwright does: what one call leaves on window the next one finds. The script's own scope is
    // a sandbox in front of the page's window: without the `with`, `n++` on one of the page's globals would count in the sandbox)
    page: (f, a) => run('content', `with (window) { const x = 0${DONE.replace('%', src(f, a))}; }`, []),
    chrome: (f, a) => run('chrome', `const x = 0${DONE.replace('%', src(f, a))}`, []),
    navigate: url => inTurn(async () => { await context('content'); await send('WebDriver:Navigate', { url }); }),
    screenshot: () => inTurn(async () => { await context('content'); return Buffer.from((await send('WebDriver:TakeScreenshot', { full: false, hash: false })).value, 'base64'); }),
    disconnect: () => sock.destroy(),
    async end() { await Promise.race([send('WebDriver:DeleteSession').catch(() => {}), sleep(3000)]); sock.destroy(); },
  };
}

async function launch({ prefs = {} } = {}) {
  const all = [], free = [];
  return {
    version: () => 'Firefox (Marionette)',
    async newContext({ viewport = { width: 1280, height: 720 }, deviceScaleFactor = 1 } = {}) {
      const at = free.findIndex(f => f.dpr === deviceScaleFactor);
      let ff = free.splice(at, at < 0 ? 0 : 1)[0];
      if (!ff) all.push(ff = await start(deviceScaleFactor, prefs));
      const pts = new Map();     // the fingers down: id -> where, CSS px
      const touch = (id, state, [x, y]) => ff.chrome(([id, state, x, y]) => new Promise(done => {
        const U = Ci.nsIDOMWindowUtils, r = gBrowser.selectedBrowser.getBoundingClientRect(), d = window.devicePixelRatio;
        window.windowUtils.sendNativeTouchPoint(id, U[state], Math.round((window.mozInnerScreenX + r.x + x) * d), Math.round((window.mozInnerScreenY + r.y + y) * d), 1, 90, () => done());
      }), [id, state, x, y]);
      const down = (id, q) => { pts.set(id, q); return touch(id, 'TOUCH_CONTACT', q); };
      const up = (id, state) => { const q = pts.get(id); pts.delete(id); return q && touch(id, state, q); };
      const size = async ({ width, height }) => {
        await ff.chrome(([w, h]) => {     // (a window has a least width, so the page's element is sized, not the window)
          Object.assign(gBrowser.selectedBrowser.style, { minWidth: `${w}px`, maxWidth: `${w}px`, minHeight: `${h}px`, maxHeight: `${h}px` });
          window.resizeTo(Math.max(w, 600) + 40, h + 250);
        }, [width, height]);
        for (let k = 0; ; k++) {
          const s = await ff.page(() => new Promise(r => requestAnimationFrame(() => r([innerWidth, innerHeight]))));
          if (s[0] === width && s[1] === height) return;
          if (k > 100) throw new Error(`marionette.js: the page is ${s.join('x')}, not ${width}x${height}`);
          await sleep(30);
        }
      };
      await size(viewport);
      const page = {
        goto: async url => { await ff.navigate(url); await ff.page(() => { addEventListener('contextmenu', e => e.preventDefault()); }); },
        evaluate: (f, a) => ff.page(f, a),
        waitForTimeout: sleep,
        setViewportSize: size,
        addStyleTag: ({ content }) => ff.page(css => { const s = document.createElement('style'); s.textContent = css; document.head.append(s); }, content),
        screenshot: async ({ path: to } = {}) => { const png = await ff.screenshot(); if (to) fs.writeFileSync(to, png); return png; },     // (the whole viewport)
        locator: sel => ({
          boundingBox: () => ff.page(s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: r.height }; }, sel),
          async tap() { const r = await this.boundingBox(); if (!r) throw new Error(`no ${sel}`); await down(99, [r.x + r.width / 2, r.y + r.height / 2]); await sleep(60); await up(99, 'TOUCH_REMOVE'); },
        }),
      };
      return {
        newPage: async () => page,
        newCDPSession: async () => ({
          // (as touch.js sends them: a landing and a move name every finger, a touchEnd those that lift)
          send: async (method, { type, touchPoints }) => {
            if (method !== 'Input.dispatchTouchEvent') throw new Error(`marionette.js: no ${method}`);
            if (type === 'touchEnd') return Promise.all((touchPoints.length ? touchPoints.map(t => t.id) : [...pts.keys()]).map(id => up(id, 'TOUCH_REMOVE')));
            if (type === 'touchCancel') return Promise.all([...pts.keys()].map(id => up(id, 'TOUCH_CANCEL')));
            return Promise.all(touchPoints.filter(({ id, x, y }) => { const q = pts.get(id); return !q || q[0] !== x || q[1] !== y; }).map(({ id, x, y }) => down(id, [x, y])));
          },
        }),
        async close() { await Promise.all([...pts.keys()].map(id => up(id, 'TOUCH_CANCEL'))); await ff.navigate('about:blank'); free.push(ff); },
      };
    },
    close: () => Promise.all(all.map(f => f.close())),
  };
}

module.exports = { launch, connect, executable };
