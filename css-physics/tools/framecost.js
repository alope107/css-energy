// node tools/framecost.js [-r reps=3] [-n frames=120] [-dt ms=16.667] [-w from-to,…] [-scene name] a.html b.html … : style + layout, frame by frame
// Every page runs in chrome-headless-shell under begin-frame control: a frame is one call that moves the page's clock by
// exactly dt, however slow the machine, so one step runs per frame (or two, at -dt 33.3) and pages whose physics is the same go
// through the same states. Per page and frame: the main thread's CPU time in each style pass and in layout, the least of the
// reps; the pages take turns frame by frame. Prints each window's mean per frame [first pass, second pass] and its ratio to the
// first page. Give the first page twice (a copy) for the noise. Load costs time, not truth: ±2% here at 85% CPU pressure.
// tr.js measures the live page instead: there a slow frame runs two steps, a fast one none, so two pages rarely do the same work.
// First it compares the states (#LS's registers): how far each page is from the first, and from which frame on.
// SHELL_BIN: another chrome-headless-shell. MARKS=1: a line per frame.
const fs = require('fs'), os = require('os'), path = require('path'), {spawn} = require('child_process');
const argv = process.argv.slice(2), opt = (k, d) => { const i = argv.indexOf(k); return i < 0 ? d : argv.splice(i, 2)[1]; };
const reps = +opt('-r', 3), N = +opt('-n', 120), DT = +opt('-dt', 1000 / 60), scene = opt('-scene');
const windows = (opt('-w') || `0-${N}`).split(',').map(w => w.split('-').map(Number)), pages = argv;

function shell() {
  if (process.env.SHELL_BIN) return process.env.SHELL_BIN;
  const at = process.env.PLAYWRIGHT_BROWSERS_PATH || path.join(os.homedir(), '.cache/ms-playwright');
  const v = fs.readdirSync(at).filter(d => d.startsWith('chromium_headless_shell-')).sort((a, b) => a.split('-')[1] - b.split('-')[1]).pop();
  if (!v) throw new Error(`no chrome-headless-shell in ${at} (SHELL_BIN=)`);
  return path.join(at, v, 'chrome-headless-shell-linux64/chrome-headless-shell');
}

async function browser() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'framecost-'));
  const proc = spawn(shell(), ['--no-sandbox', '--remote-debugging-port=0', `--user-data-dir=${dir}`, '--enable-begin-frame-control',
    '--run-all-compositor-stages-before-draw', '--hide-scrollbars', '--disable-gpu'], {stdio: ['ignore', 'ignore', 'pipe']});
  const url = await new Promise((res, rej) => {
    let s = '';
    proc.stderr.on('data', d => { s += d; const m = s.match(/ws:\/\/\S+/); if (m) res(m[0]); });
    proc.on('exit', () => rej(new Error('the shell exited: ' + s.slice(-300))));
  });
  const ws = new WebSocket(url), wait = new Map(), on = {};
  await new Promise(r => { ws.onopen = r; });
  let id = 0;
  ws.onmessage = m => {
    const d = JSON.parse(m.data), w = wait.get(d.id);
    if (w) { wait.delete(d.id); d.error ? w[1](new Error(d.error.message)) : w[0](d.result); } else if (on[d.method]) on[d.method](d.params);
  };
  const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
    wait.set(++id, [res, rej]);
    ws.send(JSON.stringify({id, method, params, ...(sessionId && {sessionId})}));
  });
  const close = async () => {
    ws.close();
    proc.kill();
    await new Promise(r => { proc.on('exit', r); setTimeout(r, 3000); });
    fs.rmSync(dir, {recursive: true, force: true, maxRetries: 5});
  };
  return {send, on, close};
}

async function open(b, file) {
  const {targetId} = await b.send('Target.createTarget', {url: 'about:blank', width: 1000, height: 800, enableBeginFrameControl: true});
  const {sessionId: s} = await b.send('Target.attachToTarget', {targetId, flatten: true});
  await b.send('Emulation.setDeviceMetricsOverride', {width: 1000, height: 800, deviceScaleFactor: 1, mobile: false}, s);
  b.send('Page.navigate', {url: 'file://' + path.resolve(file)}, s).catch(() => {});
  const js = async expression => {
    const r = await b.send('Runtime.evaluate', {expression, returnByValue: true}, s);
    if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
    return r.result.value;
  };
  for (const t0 = Date.now(); !await js(`document.readyState === 'complete' && !!document.getElementById('LS')`);) {
    if (Date.now() - t0 > 60000) throw new Error(`${file}: not loaded in 60 s`);
    await new Promise(r => setTimeout(r, 50));
  }
  // (the clock from 50 s on: its digits are as coarse as they mostly are, and builds from before 2026-12-23 step twice a frame, in
  // some loads, in its first second: solver/clock.py)
  await js(`document.head.append(Object.assign(document.createElement('style'), {textContent: '#LT{animation-delay:-50s,0s,0s}'}))`);
  if (scene) await js(`document.getElementById('sc-${scene}').checked = true`);
  // (frame times ahead of the machine's own clock: Blink takes no frame time from the past, it reads the clock instead)
  let t = os.uptime() * 1000 + 1e6;
  return {js, frame: () => b.send('HeadlessExperimental.beginFrame', {frameTimeTicks: t += DT, interval: DT}, s)};
}

const STATE = `(() => { const c = getComputedStyle(document.getElementById('LS')), o = []; for (let i = 0; c.getPropertyValue('--X' + i) !== ''; i++)
  for (const k of ['X', 'Y', 'Z', 'OA', 'OB', 'OC', 'VX', 'VY', 'VZ', 'WX', 'WY', 'WZ', 'SC']) o.push(+c.getPropertyValue('--' + k + i)); return o; })()`;
const sum = v => v.reduce((a, x) => a + x, 0), mean = v => (v.length ? sum(v) / v.length : 0);

(async () => {
  if (pages.length < 1) throw new Error('no page given');
  const cost = pages.map(() => []), states = pages.map(() => []);     // cost[page][rep][frame] = {passes: [ms …], layout: ms}
  for (let r = 0; r < reps; r++) {
    const b = await browser(), P = [], events = [];
    for (const f of pages) P.push(await open(b, f));
    b.on['Tracing.dataCollected'] = d => events.push(...d.value.filter(e => /^(UpdateLayoutTree|Layout|TimeStamp)$/.test(e.name)));
    await b.send('Tracing.start', {transferMode: 'ReportEvents', traceConfig: {includedCategories: ['devtools.timeline'], excludedCategories: ['*'], recordMode: 'recordContinuously'}});
    for (let i = 0; i < N; i++) {
      for (let j = 0; j < P.length; j++) {
        const k = (i + j + r) % P.length;
        await P[k].js(`console.timeStamp('${k} ${i}')`);
        await P[k].frame();
      }
      if (!r) for (let k = 0; k < P.length; k++) states[k].push(await P[k].js(STATE));
    }
    const done = new Promise(res => { b.on['Tracing.tracingComplete'] = res; });
    await b.send('Tracing.end');
    await done;
    await b.close();
    for (const k in P) cost[k][r] = Array.from({length: N}, () => ({passes: [], layout: 0}));
    const byThread = Map.groupBy(events.sort((a, c) => a.ts - c.ts), e => `${e.pid} ${e.tid}`);
    for (const es of byThread.values()) {
      let at = null, layoutEnd = 0;     // (a page is a process: its stamps say which, and which frame)
      for (const e of es) {
        const ms = (e.tdur ?? e.dur) / 1000;
        if (e.name === 'TimeStamp') { const m = e.args.data.message.match(/^(\d+) (\d+)$/); if (m) at = cost[m[1]][r][m[2]]; }
        else if (at && e.ph === 'X' && e.name === 'UpdateLayoutTree') at.passes.push(ms);
        else if (at && e.ph === 'X' && e.ts >= layoutEnd) { at.layout += ms; layoutEnd = e.ts + e.dur; }     // (nested layouts once)
      }
    }
  }
  const name = k => path.basename(pages[k]);
  for (let k = 1; k < pages.length; k++) {
    const off = states[k].map((s, i) => Math.max(...s.map((v, j) => Math.abs(v - states[0][i][j])))), first = off.findIndex(d => d > 1e-3);
    console.log(`state of ${name(k)} against ${name(0)}: ${Math.max(...off) ? `up to ${Math.max(...off).toExponential(1)} off${first < 0 ? '' : `, over 1e-3 from frame ${first} on`}` : 'identical'}`);
  }
  const awake = states[0].map(s => s.filter((v, i) => i % 13 === 12 && v < 30.5).length);     // (SLEEP_K at RATE 60)
  const total = f => sum(f.passes) + f.layout, least = (k, i, of) => Math.min(...cost[k].map(rep => of(rep[i])));
  for (const [a, z0] of windows) {
    const z = Math.min(z0, N), frames = Array.from({length: z - a}, (_, i) => a + i);
    console.log(`frames ${a}-${z}, ${Math.min(...awake.slice(a, z))}-${Math.max(...awake.slice(a, z))} bodies awake: CPU ms a frame [first pass, second], ${reps} reps, dt ${DT.toFixed(2)} ms`);
    for (const k in pages) {
      const ms = mean(frames.map(i => least(k, i, total))), pass = n => mean(frames.filter(i => cost[k][0][i].passes.length > n).map(i => least(k, i, f => f.passes[n] ?? Infinity)));
      const perRep = cost[k].map((rep, r) => sum(rep.slice(a, z).map(total)) / sum(cost[0][r].slice(a, z).map(total)));
      console.log(`  ${name(k).padEnd(24)} ${ms.toFixed(2)} [${pass(0).toFixed(2)}, ${pass(1).toFixed(2)}] layout ${mean(frames.map(i => least(k, i, f => f.layout))).toFixed(2)}`
        + `  ratio ${(ms / mean(frames.map(i => least(0, i, total)))).toFixed(3)} (per rep ${perRep.map(x => x.toFixed(3)).join(' ')})`);
      if (process.env.MARKS) for (const i of frames) console.log(`    ${i} ${least(k, i, total).toFixed(2)}`);
    }
  }
})().catch(e => { console.error(e); process.exit(1); });
