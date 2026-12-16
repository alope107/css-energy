// samestate.js a.html b.html [frames=240]: run both css-physics pages, sample the body state (X/Y/Z/QX.. of every body,
// read on #LW) with the step clock --TP (on #LT) each frame, and compare the samples taken at the same TP.
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const out = [];
  for (const f of process.argv.slice(2, 4)) {
    const p = await b.newPage({ viewport: { width: 1000, height: 800 } });
    await p.goto('file://' + require('path').resolve(f));
    const lim = +(process.argv[4] || 240);
    out.push(await p.evaluate(lim => new Promise(res => {
      const m = {}; const names = []; let n = 0;
      for (let i = 0; i < 64; i++) for (const n of ['X', 'Y', 'Z', 'QX', 'QY', 'QZ', 'VX', 'VY', 'VZ', 'SC']) names.push('--' + n + i);
      names.push('--GI', '--GT');
      (function f() { const c = getComputedStyle(document.getElementById('LW')); const tp = getComputedStyle(document.getElementById('LT')).getPropertyValue('--TP'); n++;
        m[tp] = names.map(n => c.getPropertyValue(n)).join(',');
        if (n < lim) requestAnimationFrame(f); else res(m); })();
    }), lim));
    await p.close();
  }
  await b.close();
  console.log(out.map(o => Object.keys(o).length + ' keys: ' + Object.keys(o).slice(0, 8).join(' ')).join('\n'));
  const [a, c] = out; let same = 0, diff = 0, first = null;
  for (const k of Object.keys(a)) if (k in c) { if (a[k] === c[k]) same++; else { diff++; if (!first) first = k; } }
  console.log('common TP samples', same + diff, 'identical', same, 'different', diff, first ? 'first diff at TP ' + first : '');
  if (first) { const x = a[first].split(','), y = c[first].split(','); for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) { console.log(i, x[i], y[i]); if (i > 10) break; } }
})();
