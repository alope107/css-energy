// blank.js page.html [case,...]: no face is drawn blank through a portal crossing when raster and decodes come late (pass/fail
// per case; no case: all). A real GPU's timing without one: GPU compositing with the real scheduler, and the GPU process
// stopped STOP ms (60) of every STOP + RUN (30), so tiles land frames after they're asked for. Every frame the compositor
// hands over is read from a trace (its quads, not its pixels). A frame fails if in it
//   missing   a tile in view had no content: drawn as nothing where the layer isn't opaque (what's behind shows: black in the
//             room, the window's grey in a window), else as the face's background colour
//   deferred  a tile was rastered without an image, whose decode was still to come (cc's checker imaging)
//   memory    the tile manager ran out of its budget (tiles in view get none)
//   fallback  the display compositor couldn't read a tile or a render pass: Chrome draws it flat white
// The cases are step60.js's crossings, here with late raster and in real time. SELF=1 runs three that must be caught: a tile
// budget too small for the view, a 3D page with an async image (<img decoding=async>: the only images Chrome defers), and a
// layer drawn with tiles missing under a trackpad's scroll. DPR=2 SIZE=1512x860 (a MacBook's window); CHROME=/path; TRACE=dir keeps
// the traces; V=1 lists each blank layer. What it can't show is Metal's and Core Animation's own: docs/ARCHITECTURE.md §4. Harness only.
process.env.GPU = '1';
const fs = require('fs'), path = require('path'), L = require('./lib.js'), V = require('../../shared/js/verdict.js')();
const E = process.env, [width, height] = (E.SIZE || '1512x860').split('x').map(Number), DPR = +(E.DPR || 2), SLOWER = +(E.SLOWER || 30);
// raster SLOWER times slower: each tile drawn that many times over, on one thread, by the CPU (the switch does nothing to GPU raster)
const LATE = ['--disable-gpu-rasterization', `--slow-down-raster-scale-factor=${SLOWER}`, '--num-raster-threads=1'];
const W = {iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0};
const CASES = {
  ww: {ix0: 0, iz0: -470, iYT: 0, ...W},                                                     // wall to wall, straight in
  wwo: {ix0: -50, iz0: -470, iYT: 0.45, ...W},                                               // at an angle
  opp: {ix0: 0, iz0: -470, iYT: 0, ...W, iPBs: 6, iPBx: 0, iPBz: 560},                       // out of the opposite wall
  wf: {ix0: 0, iz0: -470, iYT: 0, ...W, iPBs: 1, iPBx: 250, iPBy: 0, iPBz: 250},             // out of the floor
};
const wait = ms => new Promise(r => setTimeout(r, ms));

async function trace(t, fn) {
  const events = [], add = d => events.push(...d.value); t.cdp.on('Tracing.dataCollected', add);
  await t.cdp.send('Tracing.start', {transferMode: 'ReportEvents', traceConfig: {recordMode: 'recordAsMuchAsPossible', traceBufferSizeInKb: 1000000,
    includedCategories: ['cc', 'viz', 'blink.user_timing', 'disabled-by-default-viz.quads', 'disabled-by-default-cc.debug.quads']}});
  await fn();
  const done = new Promise(r => t.cdp.once('Tracing.tracingComplete', r)); await t.cdp.send('Tracing.end'); await done; t.cdp.off('Tracing.dataCollected', add);
  return events;
}
// what went wrong in the frames of a trace. A missing tile is a solid quad: transparent (a solid tile that's transparent
// makes none), or of a colour in a layer that has tiles too; and cc counts them itself (the instant event)
function read(events) {
  const at = events.find(e => e.name === 'crossed'), ms = e => at ? Math.round((e.ts - at.ts) / 1000) : 0, r = {frames: 0, missing: [], deferred: 0, memory: 0, fallback: 0, layers: {}};
  for (const e of events) {
    const f = e.args && e.args.snapshot && e.args.snapshot.frame;
    if (f && f.render_passes) { r.frames++; let n = 0;
      for (const p of f.render_passes) for (const q of p.quad_list || []) if (q.material === 5 && /, 0\.0+\)?$/.test(q.color)) { n++; const k = p.output_rect.slice(2).join('x'); r.layers[k] = (r.layers[k] || 0) + 1; }
      if (n) r.missing.push([ms(e), n]); }
    else if (e.name === 'TileBasedLayerImpl::AppendQuads checkerboard') (r.counted ||= []).push([ms(e), e.args.missing_tile_count]);
    else if (e.name === 'CheckerImageTracker::DeferImageDecode' && e.ph !== 'e' && e.ph !== 'E') r.deferred++;
    else if (e.name === 'DidPrepareTiles' && e.args.state) { const p = e.args.state.global_state.tree_priority; (r.pri ||= {})[p] = (r.pri[p] || 0) + 1; if (e.args.state.did_oom_on_last_assign) r.memory++; }
    else if (e.name === 'ImageContextImpl::CreateFallbackImage' && e.ph !== 'e' && e.ph !== 'E') r.fallback++;
  }
  return r;
}
function say(name, r, more = '', caught) {
  const bad = r.missing.length || r.counted || r.deferred || r.memory || r.fallback;
  const d = `${r.frames} frames, ${r.missing.length} with missing tiles${r.missing.length ? ` (${r.missing.slice(0, 8).map(([t, n]) => `${t} ms: ${n}`).join(', ')})` : ''}, cc's count ${(r.counted || []).reduce((s, x) => s + x[1], 0)}, ` +
    `${r.deferred} deferred decodes, ${r.memory} out of memory, ${r.fallback} fallbacks${more}`;
  V.ok(name, caught ? caught(r) : r.frames > 5 && !bad && !/NEVER/.test(more), d);
  if (E.V && Object.keys(r.layers).length) console.log('  ', JSON.stringify(r.layers));
}
async function crossing(name, ini, {args = [], slow = true, during} = {}) {
  const t = await L.openAt(process.argv[2], ini, {page: {viewport: {width, height}, deviceScaleFactor: DPR}, launch: {extraArgs: ['--default-tile-width=512', '--default-tile-height=512', ...(slow ? LATE : []), ...args]}});
  let crossed = false;
  try {
    const A = await L.arena(t); await t.p.mouse.move(A.cx, A.cy); await L.frames(t.p, 40);
    const events = await trace(t, async () => {
      const ctl = {}, walk = L.hold(t, 'ArrowUp', 1e9, {ctl, rate: 10}); let on = true; const extra = during && (async () => { while (on) { await during(t, A); } })();
      // (the crossing as the page sees it, by frame: a poll from here sees it frames later)
      crossed = await t.p.evaluate(() => new Promise(res => { const s = getComputedStyle(document.getElementById('LS')), g = n => +s.getPropertyValue('--' + n); let x = g('X0'), z = g('Z0'), n = 0, after = -1;
        const f = () => { const a = g('X0'), b = g('Z0'); if (after < 0 && Math.hypot(a - x, b - z) > 200) { performance.mark('crossed'); after = 0; } x = a; z = b;
          if (after >= 0 && after++ > 25) return res(true); if (n++ > 400) return res(false); requestAnimationFrame(f); }; requestAnimationFrame(f); }));
      on = false; await extra; ctl.stop = true; await walk;
    });
    if (E.TRACE) { fs.mkdirSync(E.TRACE, {recursive: true}); fs.writeFileSync(path.join(E.TRACE, name + '.json'), JSON.stringify(events)); }
    return [read(events), crossed ? '' : ', NEVER CROSSED'];
  } finally { await t.b.close(); }
}

(async () => {
  const names = process.argv[3] ? process.argv[3].split(',') : Object.keys(CASES);
  if (E.SELF) {
    let r, more; const hit = k => r => k === 'missing' ? r.missing.length > 0 && !!r.counted : r[k] > 0;
    const which = process.argv[3] || 'budget,scroll';
    if (/budget/.test(which)) { [r, more] = await crossing('budget', CASES.ww, {args: ['--force-gpu-mem-available-mb=24'], slow: false}); say('self budget: caught', r, more, r => r.memory > 0 && r.missing.length > 0); }
    if (/scroll/.test(which)) { let k = 0; [r, more] = await crossing('scroll', CASES.ww, {during: async (t, A) => { await t.cdp.send('Input.dispatchMouseEvent', {type: 'mouseWheel', x: A.cx, y: A.cy, deltaX: 0, deltaY: k++ % 2 ? 4 : -4}).catch(() => {}); await wait(16); }}); say('self scroll: caught', r, more + ' ' + JSON.stringify(r.pri), hit('missing')); }
    return;
  }
  for (const n of names) { const [r, more] = await crossing(n, CASES[n]); say(n, r, more); }
})().then(V.done, V.crash);
