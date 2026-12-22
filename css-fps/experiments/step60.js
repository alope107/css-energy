// step60.js page.html scenario[,scenario...] [ms=1400]: a portal crossing at an exact 60 fps, however slow the machine: chrome-
// headless-shell's begin-frame control (one CDP call per frame, 1/60 s of page time each) while the up arrow is held,
// every frame from 250 ms before the crossing to 500 after saved to out/step/<scenario>/NNN.jpg, with the camera per frame in
// cam.json. A screencast skips frames on a slow machine; this doesn't. Then experiments/flicker.py out/step/*.
// SHELL=/path/chrome-headless-shell; YAW=rad, DX=, DZ=: turn and shift the start; HZ=60; SIZE=960x540; Q=hi|med|lo|min;
// DPR=2. Chrome waits for all raster before each frame here (begin-frame control needs it), so a late tile never shows:
// what's wrong in these frames is the page's geometry or state. GPU compositing on SwiftShader. Harness only.
const fs = require('fs'), path = require('path'), cp = require('child_process'), os = require('os');
const C = {iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480};
const W = {iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0};
const S = {
  ww: {ix0: 0, iz0: -440, iYT: 0, ...W}, wwo: {ix0: -60, iz0: -440, iYT: 0.45, ...W}, wwp: {ix0: 60, iz0: -440, iYT: -0.45, ...W},
  wwq: {ix0: -110, iz0: -460, iYT: 0.85, ...W}, wwr: {ix0: 110, iz0: -460, iYT: -0.85, ...W},
  opp: {ix0: 0, iz0: -440, iYT: 0, ...W, iPBs: 6, iPBx: 0, iPBz: 560}, same: {ix0: 0, iz0: -440, iYT: 0.3, ...W, iPBs: 5, iPBx: 250, iPBz: -560},
  fw: {ix0: 0, iz0: -130, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  wf: {ix0: 0, iz0: -440, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 1, iPBx: 250, iPBy: 0, iPBz: 250},
  wc: {ix0: 0, iz0: -440, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 2, iPBx: 250, iPBy: -440, iPBz: 250},
  cor: {ix0: 480, iz0: -440, iYT: 0, ...C}, ca1: {ix0: 390, iz0: -450, iYT: 0.68, ...C}, cb1: {ix0: 450, iz0: -390, iYT: 0.89, ...C},
};
const HS = process.env.SHELL_BIN || `${os.homedir()}/chrome-for-testing/159.0.8154.33/chrome-headless-shell-linux64/chrome-headless-shell`;
const [w, h] = (process.env.SIZE || '960x540').split('x').map(Number), DT = 1000 / +(process.env.HZ || 60);
(async () => {
  const [page, names, MS = 1400] = process.argv.slice(2);
  for (const name of names.split(',')) {
    const ini = {...S[name]}; if (process.env.YAW) ini.iYT += +process.env.YAW; if (process.env.DX) ini.ix0 += +process.env.DX; if (process.env.DZ) ini.iz0 += +process.env.DZ;
    const html = fs.readFileSync(page, 'utf8').replace(/#INI\{[^}]*\}/, x => Object.entries(ini).reduce((s, [k, v]) => { const r = new RegExp(`--${k}:[^;}]*`); if (!r.test(s)) throw new Error('no --' + k); return s.replace(r, `--${k}:${v}`); }, x));
    const tmp = path.resolve(path.dirname(page), `_st${process.pid}.html`), prof = fs.mkdtempSync(path.join(os.tmpdir(), 'st60-')); fs.writeFileSync(tmp, html);
    const br = cp.spawn(HS, ['--no-sandbox', '--remote-debugging-port=0', `--user-data-dir=${prof}`, '--enable-begin-frame-control', '--run-all-compositor-stages-before-draw',
      '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars', ...(process.env.GPU_ARGS || '').split(' ').filter(Boolean)], {stdio: ['ignore', 'ignore', 'pipe']});
    try {
      const url = await new Promise((r, j) => { let s = ''; br.stderr.on('data', d => { s += d; const m = s.match(/ws:\/\/\S+/); if (m) r(m[0]); }); br.on('exit', () => j(new Error('shell exited: ' + s.slice(-300)))); });
      const ws = new WebSocket(url); await new Promise(r => { ws.onopen = r; }); let id = 0; const wait = new Map();
      ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && wait.has(d.id)) { const [r, j] = wait.get(d.id); wait.delete(d.id); d.error ? j(new Error(d.error.message)) : r(d.result); } };
      let sid; const send = (method, params = {}) => new Promise((r, j) => { wait.set(++id, [r, j]); ws.send(JSON.stringify({id, method, params, ...(sid && {sessionId: sid})})); });
      const {targetId} = await send('Target.createTarget', {url: 'about:blank', width: w, height: h, enableBeginFrameControl: true});
      ({sessionId: sid} = await send('Target.attachToTarget', {targetId, flatten: true}));
      await send('Emulation.setDeviceMetricsOverride', {width: w, height: h, deviceScaleFactor: +(process.env.DPR || 1), mobile: false});
      send('Page.navigate', {url: 'file://' + tmp}).catch(() => {});
      let ft = 10000; const frame = shot => send('HeadlessExperimental.beginFrame', {frameTimeTicks: (ft += DT), interval: DT, ...(shot && {screenshot: {format: 'jpeg', quality: 85}})});
      const js = async e => { const r = await send('Runtime.evaluate', {expression: e, returnByValue: true}); if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300)); return r.result.value; };
      const t0 = Date.now(); for (;;) { await frame(); if (await js(`document.readyState==='complete'&&!!document.querySelector('.cam')`)) break; if (Date.now() - t0 > 30000) throw new Error('not loaded'); }
      if (process.env.Q) await js(`document.getElementById('q${process.env.Q}').checked=true`);
      send('Input.dispatchMouseEvent', {type: 'mouseMoved', x: w / 2, y: h / 2}).catch(() => {});
      for (let i = 0; i < 90; i++) await frame();
      const key = (type, auto) => send('Input.dispatchKeyEvent', {type, key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38, autoRepeat: !!auto}).catch(() => {});
      const st = `(()=>{const c=getComputedStyle(document.querySelector('.cam')),g=n=>+c.getPropertyValue('--'+n);const w=P=>{const e=getComputedStyle(document.querySelector('.cam>.p'+P+'>.win'));return P+' K'+e.getPropertyValue('--K')+' xn'+(+e.getPropertyValue('--xn')).toFixed(1)+' wof'+e.getPropertyValue('--wof')};return [g('ex'),g('ey'),g('ez'),g('vyt'),g('cpt'),w('A')+' | '+w('B')]})()`;
      key('rawKeyDown'); const log = [], shots = []; let cross = -1;
      for (let i = 0; i < MS / DT; i++) {
        if (i * DT > 500 && i % 2 === 0) key('rawKeyDown', true);      // (the key's own repeat, after its delay)
        const r = await frame(true); shots.push(r.screenshotData || null); log.push(await js(st));
        const a = log[i - 1], b = log[i]; if (cross < 0 && a && Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) > 40) cross = i;
        if (cross >= 0 && (i - cross) * DT > 500) break;
      }
      const dir = `out/step/${name}${process.env.TAG || ''}`; fs.rmSync(dir, {recursive: true, force: true}); fs.mkdirSync(dir, {recursive: true});
      const from = Math.max(0, cross < 0 ? 0 : cross - Math.round(250 / DT)); let n = 0;
      shots.forEach((s, i) => { if (i >= from && s) { fs.writeFileSync(`${dir}/${String(i).padStart(3, '0')}.jpg`, Buffer.from(s, 'base64')); n++; } });
      fs.writeFileSync(`${dir}/cam.json`, JSON.stringify({cross, log}));
      console.log(`${name}: ${cross < 0 ? 'NEVER CROSSED, last ' + JSON.stringify(log.at(-1)) : 'crossed at frame ' + cross}, ${n} frames, ${shots.filter(s => !s).length} without damage`);
      ws.close();
    } finally { br.kill(); await new Promise(r => { br.on('exit', r); setTimeout(r, 2000); }); fs.rmSync(prof, {recursive: true, force: true, maxRetries: 5}); fs.unlinkSync(tmp); }
  }
})();
