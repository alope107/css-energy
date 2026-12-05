// ltwake.js page.html: at idle, which custom properties of #LS, #LT, #LM and #LW change from frame to frame (animated
// ones included), marked [inh] when inherited (any of those changing restyles everything below). TOUCH=1: on a touch
// screen (touch.js's phone viewport), where the pads and the follower are read every pass.
const L = require('../tools/lib.js');
(async () => {
  const opts = process.env.TOUCH ? {page: {viewport: {width: 915, height: 412}, deviceScaleFactor: 1, isMobile: true, hasTouch: true}} : {};
  const t = await L.open(process.argv[2], opts);
  await t.p.waitForTimeout(+(process.env.WAIT || 3000));
  const r = await t.p.evaluate(async () => {
    const inh = {};
    for (const sh of document.styleSheets) for (const ru of sh.cssRules) if (ru instanceof CSSPropertyRule) inh[ru.name] = ru.inherits;
    const out = {};
    for (const id of ['LS', 'LT', 'LM', 'LW']) {
      const el = document.getElementById(id), seen = {};
      for (let k = 0; k < 30; k++) {
        await new Promise(r => requestAnimationFrame(r));
        const cs = getComputedStyle(el);
        for (let i = 0; i < cs.length; i++) { const n = cs[i]; if (n.startsWith('--')) (seen[n] = seen[n] || new Set()).add(cs.getPropertyValue(n)); }
      }
      out[id] = Object.entries(seen).filter(([n, s]) => s.size > 1).map(([n, s]) => `${inh[n] === false ? '     ' : '[inh]'} ${n} (${s.size}: ${[...s].slice(0, 3).join(' | ')})`);
    }
    return out;
  });
  for (const [k, v] of Object.entries(r)) console.log(k, v.length, v.length ? '\n  ' + v.join('\n  ') : '');
  await t.b.close();
})();
