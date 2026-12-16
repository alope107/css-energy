// random(): values in [0, 1), spread out, different for siblings and for cousins, four streams that differ;
// random-item-N in 0..N-1; .random-live changes over time.
module.exports = {
  page: 'pages/random.html',
  async check(t) {
    const r = await t.eval(() => {
      const cs = (el, p) => +getComputedStyle(el).getPropertyValue(p);
      const lists = [...document.querySelectorAll('#lists > div')];
      const vals = lists.map(l => [...l.children].map(el => [1, 2, 3, 4].map(k => cs(el, k === 1 ? '--random' : `--random-${k}`))));
      const items = lists.flatMap(l => [...l.children].map(el => [2, 3, 4, 5, 6].map(n => cs(el, `--random-item-${n}`))));
      return { vals, items, n3: cs(document.getElementById('n3'), '--random'), n3b: cs(document.getElementById('n3b'), '--random') };
    });
    const flat = r.vals.flat(2);
    t.ok('range', flat.every(v => v >= 0 && v < 1), `min ${Math.min(...flat).toFixed(4)} max ${Math.max(...flat).toFixed(4)}`);
    const first = r.vals.flat().map(v => v[0]);
    const bins = Array(10).fill(0); first.forEach(v => bins[Math.floor(v * 10)]++);
    t.ok('spread', bins.every(b => b >= 6), `200 values in 10 bins: ${bins.join(' ')}`);
    const distinct = new Set(first.map(v => v.toFixed(5))).size;
    t.ok('distinct', distinct >= 195, `${distinct}/200 distinct`);
    const cousins = r.vals[0].map((v, k) => v[0] !== r.vals[1][k][0]).filter(Boolean).length;
    t.ok('cousins differ', cousins >= 48, `${cousins}/50 same-index elements in two lists differ`);
    t.ok('nested cousins differ', r.n3 !== r.n3b, `${r.n3} vs ${r.n3b}`);
    const streams = r.vals.flat().filter(v => new Set(v).size === 4).length;
    t.ok('streams differ', streams >= 198, `${streams}/200 elements with 4 different streams`);
    // Pearson r of the first two streams. 200 independent pairs give r a spread of about 0.07, so |r| < 0.2 is about
    // 2.8σ: native random() (new values on every load) would fail it about once in 200 runs by chance. Where a reload
    // gives new values, pool three loads (600 pairs, σ ≈ 0.04, the bound about 5σ); the fallback's hash gives the same
    // values on every load, so one is all there is.
    const pairsOf = vals => vals.flat().map(v => [v[0], v[1]]);
    const readPairs = () => t.eval(() => [...document.querySelectorAll('#lists > div > *')]
      .map(el => [+getComputedStyle(el).getPropertyValue('--random'), +getComputedStyle(el).getPropertyValue('--random-2')]));
    let pairs = pairsOf(r.vals), loads = 1;
    for (let k = 0; k < 2; k++) {
      await t.page.reload(); await t.eval(() => document.fonts.ready);
      const again = await readPairs();
      if (again.every((p, i) => p[0] === pairs[i][0])) break;
      pairs = pairs.concat(again); loads++;
    }
    const corr = (() => { const a = pairs.map(p => p[0]), b = pairs.map(p => p[1]); const m = x => x.reduce((s, y) => s + y, 0) / x.length;
      const ma = m(a), mb = m(b); let n = 0, da = 0, db = 0; a.forEach((x, i) => { n += (x - ma) * (b[i] - mb); da += (x - ma) ** 2; db += (b[i] - mb) ** 2; }); return n / Math.sqrt(da * db); })();
    t.ok('streams uncorrelated', Math.abs(corr) < 0.2, `r = ${corr.toFixed(3)} over ${pairs.length} pairs (${loads} load${loads > 1 ? 's' : ''})`);
    const okItems = r.items.every(v => v.every((x, k) => Number.isInteger(x) && x >= 0 && x < k + 2));
    t.ok('random-item range', okItems, `${r.items.length} elements`);
    const a = await t.eval(() => +getComputedStyle(document.getElementById('live')).getPropertyValue('--random-live'));
    await t.page.waitForTimeout(120);
    const b = await t.eval(() => +getComputedStyle(document.getElementById('live')).getPropertyValue('--random-live'));
    t.ok('live changes', a !== b && a >= 0 && a < 1 && b >= 0 && b < 1, `${a} then ${b}`);
  },
};
