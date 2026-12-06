// elemcost.js page.html: per-element style cost while walking (IDLE=1: idle), estimated from the gaps between successive
// StyleResolver::ResolveStyle instants inside each pass (Blink emits the instant when an element's style is resolved,
// style_resolver.cc, so an element costs the gap since the previous one; the first, since the pass began). ms per pass by element (path of DEPTH ancestors).
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2], process.env.TOUCH ? {page: {viewport: {width: 915, height: 412}, deviceScaleFactor: 1, isMobile: true, hasTouch: true}} : {});
  await t.p.waitForTimeout(2500);
  const {events} = await T.record(t.p, {categories: T.CATS.invalidation + ',blink,blink_style'}, () => process.env.IDLE ? t.p.waitForTimeout(1500) : L.hold(t, 'ArrowUp', 1500));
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
