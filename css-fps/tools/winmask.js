// winmask.js page.html: once a portal is open, its window is cut out without a mask layer (pass/fail per case). Chrome
// makes one for a clip-path or an elliptical radius, sized by where the page's top left pixel falls on the window's
// plane: beside a corner that changes every frame, so the mask is repainted every frame, and where a tile of it is late
// the window is erased (the corner glitch: docs/ARCHITECTURE.md §4, "The window's cut").
//   far     two portals side by side in a corner, both windows whole on the screen
//   near    the same up close, both windows cut by the screen's edge
// A mask is a layer of 100 px or more whose size is no element's (rounded, or up as Chrome sizes a layer: a ball's shadow is 136.x px)
// and that paints one rounded box and nothing else (CDP LayerTree: a layer's element isn't always reported, so not that). GPU compositing. Harness only.
process.env.GPU = '1';
const L = require('./lib.js');
const V = require('../../shared/js/verdict.js')();
const CORNER = {iPAs: 3, iPAx: -560, iPAy: -80, iPAz: 508, iPBs: 6, iPBx: -508, iPBy: -80, iPBz: 560};
const EYES = {far: {ix0: -405, iz0: 391, iYT: 3.91}, near: {ix0: -522, iz0: 437, iYT: 3.62}};
(async () => {
  for (const [name, eye] of Object.entries(EYES)) {
    const t = await L.openAt(process.argv[2], {...CORNER, ...eye});
    await t.p.waitForTimeout(1500);
    const cdp = await t.p.context().newCDPSession(t.p); let layers = [];
    cdp.on('LayerTree.layerTreeDidChange', e => { if (e.layers) layers = e.layers; });
    await cdp.send('DOM.enable'); await cdp.send('DOM.getDocument', {depth: -1});
    // (sent with a frame that changes the layers, not on enable; frames, not 150 ms each: on a loaded machine none was
    // drawn between the two opacities, and the trace came back empty)
    for (const t0 = Date.now(); Date.now() - t0 < 30000 && layers.length <= 100;) {
      await cdp.send('LayerTree.disable'); await cdp.send('LayerTree.enable');
      for (const o of ['.99', '']) { await t.p.evaluate(o => { document.body.style.opacity = o; }, o); await L.frames(t.p, 3); await t.p.waitForTimeout(50); }
    }
    const [open, sizes] = await t.p.evaluate(() => [[...document.querySelectorAll('.cam>.pt>.win')].filter(w => getComputedStyle(w).display !== 'none').length,
      [...new Set([...document.querySelectorAll('*')].flatMap(e => { const c = getComputedStyle(e), up = v => Math.ceil(parseFloat(v)); return [e.offsetWidth + 'x' + e.offsetHeight, up(c.width) + 'x' + up(c.height)]; }))]]);
    const masks = [];
    for (const l of layers.filter(l => l.drawsContent && l.width >= 100 && l.height >= 100 && !sizes.includes(`${l.width}x${l.height}`))) {
      const s = await cdp.send('LayerTree.makeSnapshot', {layerId: l.layerId}).catch(() => null); if (!s) continue;
      const {commandLog} = await cdp.send('LayerTree.snapshotCommandLog', {snapshotId: s.snapshotId});
      const draws = commandLog.map(c => c.method).filter(m => /^draw/.test(m) && m !== 'drawPaint');
      if (draws.length === 1 && /^draw(RRect|Oval)$/.test(draws[0])) masks.push(l);
    }
    V.ok(name, open === 2 && layers.length > 100 && !masks.length,
      `${open} windows, ${layers.length} layers, ${masks.length} masks${masks.length ? ' (' + masks.map(l => `${l.width}x${l.height}`).join(' ') + ')' : ''}`);
    await t.b.close();
  }
})().then(V.done, V.crash);
