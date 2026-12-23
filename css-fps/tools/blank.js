// blank.js page.html [case,...]: no wall, floor or ceiling (nor a part of one) is drawn blank through a portal crossing when
// raster comes late (pass/fail per case; no case: all). A slow GPU's timing without one: GPU compositing in real time, every
// tile drawn SLOWER (4; at 2x 1) times over on one thread, so frames are drawn while the tiles of a newer one are still awaited
// (the line says how many). Each frame the compositor handed over is read from a trace: its quads, not its pixels. It fails if
//   missing    a tile in view had no content yet: drawn as nothing (what's behind shows: black in the room, #4a4d52 in a window).
//              Chrome gives a draw up when a layer it moves by itself, a rim's spin, lacks one (up to 3 in a row, then it
//              draws without): those frames are "held back", never seen, and no fault here
//   flat       a face with tiles in other frames was one flat colour: painted before its image was there
//   deferred   a tile was rastered without its image, the decode still to come (cc's checker imaging)
//   memory     the tile manager was out of its budget (tiles in view then get none)
//   fallback   the display compositor couldn't read a tile or a render pass, and drew it flat white
// Cases: step60.js's crossings with late raster (ww, wwo, opp, wf), `trackpad`: ww under a trackpad's scroll, the one state in
// which Chrome lets a frame through before its tiles, and `gpu`: ww rastered by the GPU as it comes.
//   SELF=1 blank.js page.html: what it looks for, provoked, must be caught (a budget of 24 MB; a page scrolled faster
//   than it's rastered; <img decoding=async>, the only images Chrome defers; a face whose image loads when it's first
//   shown). Nothing here makes the display compositor's fallback. DPR=2 SIZE=1512x860: a MacBook's window; CHROME=/path (the
//   user's version); TRACE=dir keeps the traces; V=1 lists the render passes with blank tiles.
//   blank.js trace.json: the same reading of a trace recorded elsewhere (docs/ARCHITECTURE.md §4 "The flash" has a Mac's command).
// Metal's and Core Animation's own faults can't show here: the same section says what was ruled out, and how. Harness only.
process.env.GPU = '1';
const fs = require('fs'), path = require('path'), L = require('./lib.js'), V = require('../../shared/js/verdict.js')();
const E = process.env, [width, height] = (E.SIZE || '960x540').split('x').map(Number), DPR = +(E.DPR || 1), PAGE = process.argv[2] || 'out/cascade.html';
// (by the CPU: the switch does nothing to GPU raster. At 2x a tile has 4 times the pixels: drawn once it's as late)
const LATE = ['--disable-gpu-rasterization', `--slow-down-raster-scale-factor=${E.SLOWER || Math.max(1, Math.round(4 / DPR ** 2))}`, '--num-raster-threads=1'];
const CATS = ['cc', 'viz', 'blink.user_timing', 'disabled-by-default-viz.quads'];
const W = {ix0: 0, iz0: -470, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0};
const CASES = {
  ww: {ini: W},                                                                 // wall to wall, straight in
  wwo: {ini: {...W, ix0: -50, iYT: 0.45}},                                      // at an angle
  opp: {ini: {...W, iPBs: 6, iPBx: 0, iPBz: 560}},                              // out of the opposite wall
  wf: {ini: {...W, iPBs: 1, iPBx: 250, iPBy: 0, iPBz: 250}},                    // out of the floor
  trackpad: {ini: W, during: (t, A, k) => t.cdp.send('Input.dispatchMouseEvent', {type: 'mouseWheel', x: A.cx, y: A.cy, deltaX: 0, deltaY: k % 2 ? 4 : -4})},
  gpu: {ini: W, late: false},
};
const wait = ms => new Promise(r => setTimeout(r, ms));
const launch = args => ({page: {viewport: {width, height}, deviceScaleFactor: DPR}, launch: {extraArgs: [...(DPR > 1 ? [`--force-device-scale-factor=${DPR}`, '--default-tile-width=512', '--default-tile-height=512'] : []), ...args]}});     // (a Mac's tiles at 2x. Playwright's scale alone tells the page, and draws at 1x)

async function trace(t, fn) {
  const events = [], add = d => { for (const e of d.value) events.push(e); }; t.cdp.on('Tracing.dataCollected', add);
  await t.cdp.send('Tracing.start', {transferMode: 'ReportEvents', traceConfig: {recordMode: 'recordAsMuchAsPossible', traceBufferSizeInKb: 1000000, includedCategories: CATS}});
  await fn();
  const done = new Promise(r => t.cdp.once('Tracing.tracingComplete', r)); await t.cdp.send('Tracing.end'); await done; t.cdp.off('Tracing.dataCollected', add);
  return events;
}
// what went wrong in a trace's frames. cc counts each draw's missing tiles itself; a transparent solid quad is one too (a tile
// that's transparent makes no quad). With the layer tree in the GPU process (TreesInViz, on trial on Macs) cc's count is all
// there is: the frames' quads aren't in the trace
function read(events) {
  const at = events.find(e => e.name === 'crossed') || events.find(e => e.ts), ms = e => Math.round((e.ts - at.ts) / 1000);
  const r = {frames: 0, draws: 0, awaited: 0, missing: [], counted: 0, held: 0, flat: [], deferred: 0, memory: 0, fallback: [], pri: {}, passes: {}}, faces = {};
  // (a draw with result 2 is given up only if it was a try: the fourth in a row is forced, and the GPU process draws whatever it has)
  const tries = events.filter(e => e.name === 'ProxyImpl::ScheduledActionDraw'), up = e => e.args.draw_result !== 1 && tries.some(d => d.pid === e.pid && d.tid === e.tid && d.ts <= e.ts && e.ts <= d.ts + d.dur);
  for (const e of events) {
    const s = e.args && e.args.snapshot, begins = e.ph !== 'e' && e.ph !== 'E';
    if (s && s.frame && s.frame.render_passes) {
      r.frames++; if (s.pending_tree) r.awaited++; let n = 0;
      const all = s.frame.render_passes, root = all[all.length - 1];     // (the root is no face: flat while a page loads)
      for (const p of all) { let tiles = 0, colour = 0, other = 0;
        for (const q of p.quad_list || []) { if (q.material === 10) tiles++; else if (q.material !== 5) other++; else { colour++; if (/, 0\.0+\)?$/.test(q.color)) { n++; const k = p.output_rect.slice(2).join('x'); r.passes[k] = (r.passes[k] || 0) + 1; } } }
        if (p !== root) (faces[e.pid + '/' + p.id] ||= []).push([ms(e), tiles, !tiles && !other, p.output_rect.slice(2).join('x')]); }
      if (n) r.missing.push([ms(e), n]);
    } else if (e.name === 'LayerTreeHostImpl::CalculateRenderPasses' && 'missing tiles' in e.args) { if (up(e)) r.held++; else { r.draws++; r.counted += e.args['missing tiles']; } }
    else if (e.name === 'ImageController::ProcessNextImageDecodeOnWorkerThread') r.deferred++;     // (CheckerImageTracker's own event isn't in a JSON trace)
    else if (e.name === 'DidPrepareTiles' && e.args.state) { const g = e.args.state; r.pri[g.global_state.tree_priority] = (r.pri[g.global_state.tree_priority] || 0) + 1; if (g.did_oom_on_last_assign) r.memory++; }
    else if (e.name === 'ImageContextImpl::CreateFallbackImage') { if (begins) r.fallback.push([ms(e), 1]); }
  }
  for (const f of Object.values(faces)) if (f.some(x => x[1])) for (const x of f) if (x[2]) r.flat.push([x[0], x[3]]);
  return r;
}
const bad = r => r.missing.length || r.counted || r.flat.length || r.deferred || r.memory || r.fallback.length;
const when = a => a.length ? ` (${a.slice(0, 6).map(([t, n]) => `${t} ms: ${n}`).join(', ')}${a.length > 6 ? ', …' : ''})` : '';
const tell = r => `${r.frames} frames, ${r.awaited} of them with newer tiles awaited; missing ${r.missing.length}${when(r.missing)} (cc's count ${r.counted}; ${r.held} draws held back), flat ${r.flat.length}${when(r.flat)}, ` +
  `deferred ${r.deferred}, memory ${r.memory}, fallback ${r.fallback.length}${when(r.fallback)}`;
const say = (name, good, r, more = '') => { V.ok(name, good, tell(r) + more); if (E.V && Object.keys(r.passes).length) console.log('  ', JSON.stringify(r.passes)); };
const keep = (name, events) => { if (E.TRACE) { fs.mkdirSync(E.TRACE, {recursive: true}); const f = fs.openSync(path.join(E.TRACE, name + '.json'), 'w');
  events.forEach((e, i) => fs.writeSync(f, (i ? ',\n' : '[') + JSON.stringify(e))); fs.writeSync(f, ']'); fs.closeSync(f); } return read(events); };     // (an event at a time: a trace at 2x is longer than a string can be)

async function crossing(name, {ini, during, late = true}, args = []) {
  const t = await L.openAt(PAGE, ini, launch([...(late ? LATE : []), ...args]));
  try {
    const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy); await L.frames(t.p, 40); let crossed = false;
    const r = keep(name, await trace(t, async () => {
      const ctl = {}, walk = L.hold(t, 'ArrowUp', 1e9, {ctl, rate: DPR > 1 ? 4 : 10}); let on = true;     // (at 2x a frame takes ~0.6 s here: more than 5 repeats in one, 200 px of the latch's 400, read as the other arrow)
      const more = during && (async () => { for (let k = 0; on; k++) { await during(t, A, k).catch(() => {}); await wait(16); } })();
      // (the crossing as the page sees it, frame by frame: a poll from here sees it frames later)
      crossed = await t.p.evaluate(() => new Promise(res => { const s = getComputedStyle(document.getElementById('LS')), g = n => +s.getPropertyValue('--' + n); let x = g('X0'), z = g('Z0'), n = 0, after = -1;
        const f = () => { const a = g('X0'), b = g('Z0'); if (after < 0 && Math.hypot(a - x, b - z) > 200) { performance.mark('crossed'); after = 0; } x = a; z = b;
          if (after >= 0 && after++ > 20) return res(true); if (n++ > 400) return res(false); requestAnimationFrame(f); }; requestAnimationFrame(f); }));
      on = false; await more; ctl.stop = true; await walk;
    }));
    return {r, crossed};
  } finally { await t.b.close(); }
}
// a page that isn't the game, for a control: its frames for ms after act(t)
async function other(name, html, args, ms, act) {
  const tmp = path.join(path.dirname(PAGE), `_blank${process.pid}.html`); fs.writeFileSync(tmp, html); let t;
  try { t = await L.open(tmp, launch(args)); await L.frames(t.p, 10); return keep(name, await trace(t, async () => { await act(t); await wait(ms); })); } finally { fs.unlinkSync(tmp); if (t) await t.b.close(); }
}
const FACE = 'position:absolute;left:0;top:0;width:800px;will-change:transform;', JPG = 'file://' + path.resolve(__dirname, '../textures/wall3.jpg');
const REVEAL = '<body style="background:#000;perspective:900px;transform-style:preserve-3d"><style>body>*{position:absolute;width:720px;height:480px;display:none;transform:rotateY(20deg)}.on>*{display:block}</style>', show = t => t.p.evaluate(() => document.body.classList.add('on'));
const SELF = {
  budget: async () => { const {r} = await crossing('budget', {ini: W, late: false}, ['--force-gpu-mem-available-mb=24']); say('self budget', r.memory && r.missing.length && r.counted, r); },
  // (each turn of the wheel lands further off than Chrome rasters ahead, 3000 px, and a scroll is drawn at once: no machine is fast
  // enough to have the tiles by then. It was an animation, which a quiet machine kept up with)
  late: async () => { const r = await other('late', `<body style="background:#000"><div style="${FACE}height:60000px;background:repeating-linear-gradient(20deg,#345,#89a 37px)">`,
    [...LATE, '--slow-down-raster-scale-factor=40'], 1000, async t => { for (let k = 0; k < 16; k++) { await t.cdp.send('Input.dispatchMouseEvent', {type: 'mouseWheel', x: 300, y: 200, deltaX: 0, deltaY: k % 8 < 4 ? 9000 : -9000}); await wait(150); } });
    say('self late', r.missing.length && r.counted && !r.memory, r); },
  image: async () => { const r = await other('image', REVEAL + `<img decoding=async src="${JPG}">`, [], 2000, show); say('self image', r.deferred, r); },
  load: async () => { const r = await other('load', REVEAL + `<i style="background:#889 url(${JPG})"></i><b style="background:#345;left:40%"></b>`, [], 2000, show); say('self load', r.flat.length, r); },
};

(async () => {
  if (/\.json$/.test(PAGE)) { const d = JSON.parse(fs.readFileSync(PAGE, 'utf8')), r = read(d.traceEvents || d);
    return say(path.basename(PAGE), !bad(r) && r.draws, r, `; ${r.draws} draws${r.frames ? '' : ', no quads in the trace: cc\'s count only'}; tree priority ${JSON.stringify(r.pri)}`); }
  const all = E.SELF ? SELF : CASES, names = process.argv[3] ? process.argv[3].split(',') : Object.keys(all);
  for (const n of names) if (!all[n]) throw new Error(`no case ${n}: ${Object.keys(all)}`);
  for (const n of names) {
    if (E.SELF) { await SELF[n](); continue; }
    const c = CASES[n], {r, crossed} = await crossing(n, c), smooth = r.pri.SMOOTHNESS_TAKES_PRIORITY || 0;
    // (a case that didn't make raster late, or Chrome prefer smoothness, checked nothing)
    const idle = !crossed ? '; NEVER CROSSED' : c.late !== false && !r.awaited ? '; raster was never late (SLOWER)' : c.during && !smooth ? '; no scroll seen' : '';
    say(n, !bad(r) && r.frames > 20 && !idle, r, (c.during ? `; smoothness first in ${smooth} tile assignments` : '') + idle);
  }
})().then(V.done, V.crash);
