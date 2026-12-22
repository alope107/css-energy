// elemcost.js page.html: per-element style cost while walking (IDLE=1: idle), estimated from the gaps between successive
// StyleResolver::ResolveStyle instants inside each pass (Blink emits the instant when an element's style is resolved,
// style_resolver.cc, so an element costs the gap since the previous one; the first, since the pass began). ms per pass by element (path of DEPTH ancestors).
// MOVE=1: every body dropped over two floor portals and nothing pressed (tools/movecost.js's scene)
const fs = require('fs'), path = require('path');
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  let src = process.argv[2];
  if (process.env.MOVE) {
    const page = path.join(path.dirname(src), `_move${process.pid}.html`);
    const set = (ini, k, v) => ini.replace(new RegExp(`--${k}:[^;}]*`), `--${k}:${v}`);
    const spots = [[-130, 250], [-60, 250], [-100, 300], [150, 250], [110, 210], [190, 290], [-100, 190], [150, 320], [20, 250]];
    fs.writeFileSync(page, fs.readFileSync(src, 'utf8').replace(/#INI\{[^}]*\}/, ini => {
      for (const [k, v] of Object.entries({iPAs: 1, iPAx: -100, iPAy: 0, iPAz: 250, iPBs: 1, iPBx: 150, iPBy: 0, iPBz: 250})) ini = set(ini, k, v);
      spots.forEach(([x, z], j) => { const i = j + 1; ini = set(set(set(set(ini, `ix${i}`, x), `iy${i}`, -80 - 40 * j), `iz${i}`, z), `isc${i}`, 0); });
      return ini;
    }));
    src = page;
  }
  const t = await L.open(src, process.env.TOUCH ? {page: {viewport: {width: 915, height: 412}, deviceScaleFactor: 1, isMobile: true, hasTouch: true}} : {});
  if (process.env.MOVE) fs.unlinkSync(src);
  if (process.env.Q) await t.p.evaluate(q => { document.getElementById('q' + q).checked = true; }, process.env.Q);     // (Q=min|lo|med: a quality preset)
  await t.p.waitForTimeout(process.env.MOVE ? 300 : 2500);
  for (let k = 0; k < +(process.env.GUN || 0); k++) { await L.tap(t, 'Enter'); await t.p.waitForTimeout(300); }     // (GUN=n: the nth gun)
  const {events} = await T.record(t.p, {categories: T.CATS.invalidation + ',blink,blink_style'}, () => process.env.IDLE || process.env.MOVE ? t.p.waitForTimeout(1500) : L.hold(t, 'ArrowUp', 1500));
    const recs = events.filter(e => e.ph === 'X' && e.name === 'UpdateLayoutTree').sort((a, b) => a.ts - b.ts);
  const rs = events.filter(e => e.name === 'StyleResolver::ResolveStyle').sort((a, b) => a.ts - b.ts);
  const cost = {}; let total = 0, inside = 0;
  for (const r of recs) {
    const end = r.ts + r.dur;
    const ins = rs.filter(e => e.ts >= r.ts && e.ts <= end);
    total += r.dur;
    // (before Document::recalcStyle: invalidation, animations, timelines; billed apart, not to the first element)
    const rec = events.find(e => e.ph === 'X' && e.name === 'Document::recalcStyle' && e.ts >= r.ts && e.ts <= end);
    if (rec) { cost['(before recalcStyle)'] = (cost['(before recalcStyle)'] || 0) + rec.ts - r.ts; inside += rec.ts - r.ts; }
    const t0 = rec ? rec.ts : r.ts;
    for (let k = 0; k < ins.length; k++) {
      const d = ins[k].args && (ins[k].args.data || ins[k].args); const id = d && d.nodeId;
      const dt = ins[k].ts - (k ? ins[k - 1].ts : t0);
      cost[id] = (cost[id] || 0) + dt; inside += dt;
    }
  }
  const passes = recs.length;
  await t.cdp.send('DOM.getDocument', {depth: -1});
  const cls = {};
  for (const [id, c] of Object.entries(cost)) {
    let k = '?';
    if (id[0] === '(') { cls[id] = c; continue; }
    try {
      const {object} = await t.cdp.send('DOM.resolveNode', {backendNodeId: +id});
      const r = await t.cdp.send('Runtime.callFunctionOn', {objectId: object.objectId, returnByValue: true,
        functionDeclaration: 'function(){ const DEPTH = ' + (+process.env.DEPTH || 3) + '; const p = []; let e = this; for (let i = 0; i < DEPTH && e && e.nodeType === 1; i++, e = e.parentElement) p.push(e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (e.className && typeof e.className === "string" ? "." + e.className.split(" ").join(".") : "")); return p.join(" < "); }'});
      k = r.result.value;
      if (!process.env.RAW) k = k.replace(/#r\d+/g, '#r*').replace(/\.w\d+/g, '.w*').replace(/\.b\d+/g, '.b*').replace(/\.s\d+/g, '.s*').replace(/\.d\d+/g, '.d*').replace(/\.k\d/g, '.k*');
    } catch (err) {}
    cls[k] = (cls[k] || 0) + c;
  }
  console.log(`passes ${passes}, UpdateLayoutTree ${(total / passes / 1000).toFixed(2)} ms/pass, attributed ${(inside / passes / 1000).toFixed(2)}`);
  console.log(Object.entries(cls).sort((a, b) => b[1] - a[1]).slice(0, +(process.env.TOP || 30)).map(([k, v]) => `${(v / passes / 1000).toFixed(3).padStart(7)}  ${k}`).join('\n'));
  await t.b.close();
})();
