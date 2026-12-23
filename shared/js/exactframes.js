// exactframes.js: a page driven one frame at a time, each exactly dt of page time after the last, however slow the machine
// (harness only). Two runs of the same steps draw the same frames, so frames can be compared one by one: the page against
// a changed one, or one drawing path of Chrome's against another.
//
//   const X = require('../../shared/js/exactframes.js');
//   const t = await X.open('out/cascade.html', {width: 960, height: 540, dpr: 2, mac: true});
//   const {data} = await t.frame({shot: 'png'});     // one frame, 1/60 s on (dt: ms), its picture (a Buffer; null if undamaged)
//   await t.js('document.title'); t.key('ArrowUp'); t.key('ArrowUp', 'repeat'); t.key('ArrowUp', 'up'); t.mouse(480, 270);
//   await t.traceStart(['cc', 'viz']); const events = await t.traceStop();
//   await t.close();
//
// chrome-headless-shell's begin-frame control (HeadlessExperimental.beginFrame: the compositor draws a frame when it's told
// to) with virtual time (Emulation.setVirtualTimePolicy: the renderer's clocks stand still but for the dt granted before
// each frame). Begin-frame control alone isn't exact: Blink's animation clock never goes back and any style read outside a
// frame moves it to the renderer's own clock, so with frame times behind that clock the page ran in real time (17 to 83 ms
// a frame), and with frame times far ahead of it the scheduler waited for deadlines minutes away. With both, the timeline,
// performance.now() and Chrome's smooth scrolling (what an arrow key does) agree to the frame.
// Chrome waits for every raster task before each frame here: a tile or an image that comes late on a real machine never
// shows. What's wrong in these frames is the page, or how the compositor draws it.
//   mac: what Chrome does on a Mac and not on Linux: Skia Graphite, and undamaged render passes not drawn again
//        (AllowUndamagedNonrootRenderPassToSkip, viz/common/features.cc). Not Metal, nor Core Animation.
//   bin: chrome-headless-shell (SHELL_BIN, else the newest in ~/chrome-for-testing: HeadlessExperimental is only in it);
//   features: Chrome features to turn on (a field trial's); args: more flags
const fs = require('fs'), path = require('path'), cp = require('child_process'), os = require('os');

const MAC = ['--enable-skia-graphite', '--skia-graphite-dawn-backend=swiftshader'], MACF = ['AllowUndamagedNonrootRenderPassToSkip'];
const VK = {' ': 32, Enter: 13, ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39};

function shell() {
  if (process.env.SHELL_BIN) return process.env.SHELL_BIN;
  const dir = path.join(os.homedir(), 'chrome-for-testing'), num = v => v.split('.').map(Number);
  const v = (fs.existsSync(dir) ? fs.readdirSync(dir) : []).filter(d => fs.existsSync(path.join(dir, d, 'chrome-headless-shell-linux64')))
    .sort((a, b) => { const [x, y] = [num(a), num(b)], i = x.findIndex((n, k) => n !== y[k]); return i < 0 ? 0 : y[i] - x[i]; })[0];
  if (!v) throw new Error('exactframes.js: no chrome-headless-shell in ~/chrome-for-testing (set SHELL_BIN)');
  return path.join(dir, v, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
}

async function open(file, o = {}) {
  const {width = 960, height = 540, dpr = 1, mac = false, args = [], features = [], bin = shell(), hz = 60} = o, DT = 1000 / hz;
  const on = [...(mac ? MACF : []), ...features];
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'exact-'));
  const br = cp.spawn(bin, ['--no-sandbox', '--remote-debugging-port=0', `--user-data-dir=${prof}`, '--enable-begin-frame-control',
    '--run-all-compositor-stages-before-draw', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars',
    ...(mac ? MAC : []), ...(on.length ? ['--enable-features=' + on] : []), ...args], {stdio: ['ignore', 'ignore', 'pipe']});
  const gone = new Promise(r => br.on('exit', r)); let err = '', ws;
  const close = async () => { try { if (ws) ws.close(); } catch (e) {} br.kill(); await Promise.race([gone, new Promise(r => setTimeout(r, 3000).unref())]);
    fs.rmSync(prof, {recursive: true, force: true, maxRetries: 5}); };
  try {
    const url = await new Promise((r, j) => { br.stderr.on('data', d => { err = (err + d).slice(-20000); const m = err.match(/ws:\/\/\S+/); if (m) r(m[0]); }); gone.then(() => j(new Error('the shell exited: ' + err.slice(-300)))); });
    ws = new WebSocket(url); await new Promise((r, j) => { ws.onopen = r; ws.onerror = () => j(new Error('no connection to the shell')); });
    let id = 0, budget = null, traced = null; const wait = new Map(), events = [];
    ws.onmessage = m => { const d = JSON.parse(m.data);
      if (d.id) { const w = wait.get(d.id); wait.delete(d.id); if (w) d.error ? w[1](new Error(`${w[2]}: ${d.error.message}`)) : w[0](d.result); }
      else if (d.method === 'Emulation.virtualTimeBudgetExpired') { if (budget) budget(); budget = null; }
      else if (d.method === 'Tracing.dataCollected') for (const e of d.params.value) events.push(e);
      else if (d.method === 'Tracing.tracingComplete') traced(); };
    gone.then(() => { for (const w of wait.values()) w[1](new Error(`${w[2]}: the shell exited: ${err.slice(-300)}`)); });
    const send = (method, params = {}, sessionId) => new Promise((r, j) => { wait.set(++id, [r, j, method]); ws.send(JSON.stringify({id, method, params, ...(sessionId && {sessionId})})); });
    const {targetId} = await send('Target.createTarget', {url: 'about:blank', width, height, enableBeginFrameControl: true});
    const {sessionId} = await send('Target.attachToTarget', {targetId, flatten: true});
    const page = (method, params) => send(method, params, sessionId);
    await page('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: dpr, mobile: false});
    await page('Page.enable');
    const js = async e => { const r = await page('Runtime.evaluate', {expression: e, returnByValue: true, awaitPromise: true}); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400)); return r.result.value; };
    page('Page.navigate', {url: /^\w+:/.test(file) ? file : 'file://' + path.resolve(file)}).catch(() => {});
    for (const t0 = Date.now(); ;) { if (await js(`location.href!=='about:blank'&&document.readyState==='complete'`).catch(() => false)) break;
      if (Date.now() - t0 > 60000) throw new Error('the page did not load'); await new Promise(r => setTimeout(r, 50)); }
    let base = null, vt = 0;
    // one frame: dt of virtual time (the renderer's timers and clocks), then the frame at that time
    const frame = async ({dt = DT, shot, quality = 85} = {}) => {
      const spent = new Promise(r => { budget = r; });
      const {virtualTimeTicksBase} = await page('Emulation.setVirtualTimePolicy', {policy: 'advance', budget: dt});
      if (base === null) base = virtualTimeTicksBase;
      await spent; vt += dt;
      const r = await page('HeadlessExperimental.beginFrame', {frameTimeTicks: base + vt, interval: DT, ...(shot && {screenshot: {format: shot, ...(shot === 'jpeg' && {quality})}})});
      return {hasDamage: r.hasDamage, data: r.screenshotData ? Buffer.from(r.screenshotData, 'base64') : null};
    };
    const input = (method, p) => { page(method, p).catch(() => {}); };     // (its answer comes with a later frame: not awaited)
    return {
      frame, js, send: page, browser: send, close, dt: DT, now: () => vt, stderr: () => err,
      frames: async n => { for (let i = 0; i < n; i++) await frame(); },
      // how: 'down', 'repeat', 'up'
      key: (key, how = 'down') => input('Input.dispatchKeyEvent', {type: how === 'up' ? 'keyUp' : 'rawKeyDown', key, code: key === ' ' ? 'Space' : key, windowsVirtualKeyCode: VK[key], autoRepeat: how === 'repeat'}),
      mouse: (x, y, type = 'mouseMoved', more = {}) => input('Input.dispatchMouseEvent', {type, x, y, ...more}),
      traceStart: cats => { events.length = 0; return send('Tracing.start', {traceConfig: {recordMode: 'recordAsMuchAsPossible', traceBufferSizeInKb: 1000000, includedCategories: cats}, transferMode: 'ReportEvents'}); },
      traceStop: async () => { const done = new Promise(r => { traced = r; }); await send('Tracing.end'); await done; return events.slice(); },
    };
  } catch (e) { await close(); throw e; }
}

module.exports = {open, shell};
