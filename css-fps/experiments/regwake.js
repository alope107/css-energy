// restyled.js page.html: which elements restyle while walking (IDLE=1: idle; MOUSE=1: a mouse sweep) (invalidation-tracking trace), counted per pass
const L = require('../tools/lib.js');
const T = require('../../shared/js/trace.js');
(async () => {
  const t = await L.open(process.argv[2], process.env.TOUCH ? {page: {viewport: {width: 915, height: 412}, deviceScaleFactor: 1, isMobile: true, hasTouch: true}} : {});
  await t.p.waitForTimeout(+(process.env.WAIT || 2500));
  const {events} = await T.record(t.p, {categories: T.CATS.invalidation}, async () => {
    if (process.env.IDLE) return t.p.waitForTimeout(800);
    if (process.env.MOUSE) {      // a sweep inside the look's absolute range
      const A = await L.arena(t);
      for (let k = 0; k < 50; k++) { await t.p.mouse.move(A.cx + 300 * Math.sin(k / 8) * A.u, A.cy + 100 * Math.cos(k / 11) * A.u); await t.p.waitForTimeout(16); }
      return;
    }
    return L.hold(t, 'ArrowUp', 800);
  });
  const passes = T.durations(events, 'UpdateLayoutTree').length;
  const rs = events.filter(e => e.name === 'StyleResolver::ResolveStyle' || e.name === 'StyleRecalcInvalidationTracking');
  const cnt = {};
  for (const e of events) {
    if (e.name !== 'StyleResolver::ResolveStyle') continue;
    const d = e.args && (e.args.data || e.args);
    if (d && d.nodeId) cnt[d.nodeId] = (cnt[d.nodeId] || 0) + 1;
  }
  await t.cdp.send('DOM.getDocument', {depth: -1});
  const cls = {};
  for (const [id, n] of Object.entries(cnt)) {
    let k = '?';
    try {
      const {object} = await t.cdp.send('DOM.resolveNode', {backendNodeId: +id});
      const r = await t.cdp.send('Runtime.callFunctionOn', {objectId: object.objectId, returnByValue: true,
        functionDeclaration: 'function(){ const DEPTH = ' + (+process.env.DEPTH || 4) + '; const p = []; let e = this; for (let i = 0; i < DEPTH && e && e.nodeType === 1; i++, e = e.parentElement) p.push(e.tagName.toLowerCase() + (e.id ? "#" + e.id : "") + (e.className && typeof e.className === "string" ? "." + e.className.split(" ").join(".") : "")); return p.join(" < "); }'});
      k = r.result.value;
      k = k.replace(/#L\d+/g, '#L*');
    } catch (err) {}
    cls[k] = (cls[k] || 0) + n;
  }
  const tot = Object.values(cnt).reduce((a, b) => a + b, 0);
  console.log('passes', passes, 'ResolveStyle', tot, 'per pass', (tot / passes).toFixed(0));
  console.log(Object.entries(cls).sort((a, b) => b[1] - a[1]).slice(0, +(process.env.TOP || 22)).map(([k, v]) => `${(v / passes).toFixed(1).padStart(6)}  ${k}`).join('\n'));
  await t.b.close();
})();
