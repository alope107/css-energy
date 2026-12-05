// ltwake.js page.html: at idle, which inherited properties #LT (and #LS, #LM) declare change from frame to frame
// (any of them changing restyles the whole engine below it)
const L = require('../tools/lib.js');
(async () => {
  const t = await L.open(process.argv[2]);
  await t.p.waitForTimeout(+(process.env.WAIT || 3000));
  const r = await t.p.evaluate(async () => {
    const out = {};
    for (const id of ['LT', 'LS', 'LM', 'LW']) {
      const el = document.getElementById(id);
      const names = [];
      for (const sh of document.styleSheets) for (const ru of sh.cssRules) if (ru.selectorText === '#' + id) for (const p of ru.style) if (p.startsWith('--')) names.push(p);
      const seen = {};
      for (let k = 0; k < 30; k++) {
        await new Promise(r => requestAnimationFrame(r));
        const cs = getComputedStyle(el);
        for (const n of names) (seen[n] = seen[n] || new Set()).add(cs.getPropertyValue(n));
      }
      out[id] = Object.entries(seen).filter(([n, s]) => s.size > 1).map(([n, s]) => n + ' (' + s.size + ': ' + [...s].slice(0, 3).join(' | ') + ')');
    }
    return out;
  });
  for (const [k, v] of Object.entries(r)) console.log(k, v.length, '\n  ' + v.join('\n  '));
  await t.b.close();
})();
