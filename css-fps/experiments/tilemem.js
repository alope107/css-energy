// tilemem.js page.html [scenario] [runs]: Chrome's GPU tile memory through a portal crossing (flicker.js's scenarios:
// ww, wwo, fw, wf, cor, ca1, cb1; MOUSE=1: the pointer moving all the while, as in play). Traces the cc tile manager while walking through, and prints its memory use against its limit
// per ~100 ms (from TileManager's "AssignGpuMemoryToTiles" state) and whether it ran out (tiles needed now that got no
// memory: drawn as nothing, the faces that "disappear"), plus the biggest layers by tile memory at the peak (from
// cc's layer snapshots). Run with GPU=1 (and GPU_ARGS=--force-gpu-mem-available-mb=N for a small budget). LIGHT=1: without the
// tile manager's state (no budget, but the whole crossing fits the trace buffer). Harness only.
const L = require('../tools/lib.js');
const S = {
  ww:  {ix0: 0, iz0: -300, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  wwo: {ix0: -150, iz0: -250, iYT: 0.45, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  fw:  {ix0: 0, iz0: -100, iYT: 0, iPAs: 1, iPAx: 0, iPAy: 0, iPAz: -250, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: 0},
  wf:  {ix0: 0, iz0: -300, iYT: 0, iPAs: 5, iPAx: 0, iPAy: -80, iPAz: -560, iPBs: 1, iPBx: 250, iPBy: 0, iPBz: 250},
  cor: {ix0: 480, iz0: -250, iYT: 0, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  ca1: {ix0: 250, iz0: -250, iYT: 0.679, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
  cb1: {ix0: 250, iz0: -250, iYT: 0.892, iPAs: 5, iPAx: 480, iPAy: -80, iPAz: -560, iPBs: 4, iPBx: 560, iPBy: -80, iPBz: -480},
};
const name = process.argv[3] || 'ww', RUNS = +(process.argv[4] || 1);
(async () => {
  for (let run = 0; run < RUNS; run++) {
    const page = process.env.HIDPI ? {viewport: {width: 1470, height: 720}, deviceScaleFactor: 2} : undefined;
    const t = await L.openAt(process.argv[2], S[name], {page});
    const A = await L.arena(t);
    await t.p.mouse.move(A.cx, A.cy);
    await t.p.waitForTimeout(1500);
    const events = [];
    t.cdp.on('Tracing.dataCollected', d => events.push(...d.value));
    const done = new Promise(r => t.cdp.once('Tracing.tracingComplete', r));
    await t.cdp.send('Tracing.start', {traceConfig: {recordMode: 'recordAsMuchAsPossible', traceBufferSizeInKb: 300000, includedCategories: ['cc', 'blink.user_timing', ...(process.env.LIGHT ? [] : ['disabled-by-default-cc.debug'])]}, transferMode: 'ReportEvents'});
    const ctl = {}; const walk = L.hold(t, 'ArrowUp', 20000, {ctl, rate: 10});
    let crossed = 0, x0 = null;
    let wig = !!process.env.MOUSE; const wiggle = (async () => { for (let i = 0; wig; i++) { await t.p.mouse.move(A.cx + 25 * A.u * Math.sin(i / 6), A.cy + 8 * A.u * Math.cos(i / 9)); await t.p.waitForTimeout(16); } })();
    for (let k = 0; k < 400; k++) {
      await t.p.waitForTimeout(40);
      const v = await L.state(t.p, ['X0', 'Z0']);
      if (x0 === null) x0 = v;
      if (!crossed && Math.hypot(v.X0 - x0.X0, v.Z0 - x0.Z0) > 200) { crossed = Date.now(); await t.p.evaluate(() => performance.mark('crossed')); }
      x0 = v;
      if (crossed && Date.now() - crossed > 800) break;
    }
    wig = false; await wiggle; ctl.stop = true; await walk;
    await t.cdp.send('Tracing.end'); await done;
    const names = {};
    for (const e of events) names[e.name] = (names[e.name] || 0) + 1;
    if (process.env.NAMES) console.log(Object.entries(names).filter(([n]) => /Tile|Memory|Raster|OOM|Checker/i.test(n)).map(([n, c]) => `${n} ${c}`).join('\n'));
    if (process.env.DUMP) require('fs').writeFileSync(process.env.DUMP, JSON.stringify(events));
    // (the crossing: a user-timing mark, set within ~40 ms after it)
    const mk = events.find(e => e.name === 'crossed');
    const tc = mk ? mk.ts : 0, ms = e => ((e.ts - tc) / 1000).toFixed(0);
    if (!mk) console.log(`${name} r${run}: no crossing mark in the trace (its buffer filled up?): what follows isn't the crossing`);
    const chk = events.filter(e => e.name === 'TileBasedLayerImpl::AppendQuads checkerboard');
    const prep = events.filter(e => e.name === 'DidPrepareTiles' && e.args.state);
    const oom = prep.filter(e => e.args.state.did_oom_on_last_assign);
    const lim = prep.length ? prep[0].args.state.global_state.hard_memory_limit_in_bytes / 2 ** 20 : 0;
    console.log(`${name} r${run}: ${crossed ? 'crossed' : 'NEVER CROSSED'}; budget ${lim} MB; ${prep.length} tile assignments, ${oom.length} ran out of memory; ` +
                `${chk.length} layers drawn with missing tiles (${chk.reduce((s, e) => s + e.args.missing_tile_count, 0)} tiles)`);
    // every frame the compositor built: missing tiles, and whether it was drawn (draw_result 1) or aborted (2: missing
    // tiles while animations run; Chrome forces a draw after a while)
    const crp = events.filter(e => e.name === 'LayerTreeHostImpl::CalculateRenderPasses' && e.args && 'missing tiles' in e.args);
    const drawnMissing = crp.filter(e => e.args['missing tiles'] > 0 && e.args.draw_result === 1);
    const aborted = crp.filter(e => e.args.draw_result !== 1);
    console.log(`   ${crp.length} frames built; ${drawnMissing.length} DRAWN WITH MISSING TILES` +
                (drawnMissing.length ? ` (at ${drawnMissing.map(e => ms(e) + ':' + e.args['missing tiles']).join(' ')} ms from the crossing:tiles)` : '') +
                `; ${aborted.length} aborted (${[...new Set(aborted.map(e => e.args.draw_result))].join(',')})` +
                (aborted.length ? ` at ${aborted.map(ms).join(' ')}` : ''));
    const pri = {}; for (const e of events) { const tp = e.args && (e.args.tree_priority || (e.args.state && e.args.state.global_state && e.args.state.global_state.tree_priority)); if (tp) pri[tp] = (pri[tp] || 0) + 1; }
    console.log('   tree priorities seen:', JSON.stringify(pri));
    if (process.env.V) {
      for (const e of oom) console.log(`   oom at ${ms(e)} ms, ${e.args.state.tile_count} tiles`);
      const by = {}; for (const e of chk) { const k = Math.round((e.ts - tc) / 50000) * 50; by[k] = (by[k] || 0) + e.args.missing_tile_count; }
      console.log('   missing tiles by 50 ms from the crossing:', Object.entries(by).sort((a, b) => a[0] - b[0]).map(([k, v]) => `${k}:${v}`).join(' '));
    }
    await t.b.close();
  }
})();
