// A loan calculator from radios, calc() and format.css: the drawn monthly payment, total and interest (their digit
// counters) against the amortization formula in JS, to the cent, for every combination.
const shown = cr => { const g = {}; for (const [, k, v] of cr.matchAll(/pf-f(\d+) (\d+)/g)) g[+k] = +v;
  let s = ''; for (let k = 14; k >= 0; k--) if (g[k] >= 10) s += g[k] - 10; return +s / 100; };
module.exports = {
  page: 'pages/calculator.html',
  async check(t) {
    const bad = []; let n = 0, skipped = 0;
    for (const [a, P] of [['#a100', 1e5], ['#a250', 2.5e5], ['#a400', 4e5]])
      for (const [r, R] of [['#r3', 3], ['#r5', 5], ['#r7', 7.25]])
        for (const [y, Y] of [['#y15', 15], ['#y30', 30]]) {
          for (const c of [a, r, y]) await t.page.click(c);
          const i = R / 1200, m = Y * 12, pay = P * i / (1 - (1 + i) ** -m);
          const want = [pay, pay * m, pay * m - P].map(v => Math.round(v * 100) / 100);
          const got = await t.eval(() => ['pay', 'total', 'interest'].map(id => getComputedStyle(document.getElementById(id), '::before').counterReset)).then(a => a.map(shown));
          // Firefox computes in 32-bit floats: a value past 2^24 cents, or one whose cents sit within the float's error of
          // a rounding boundary, can't come out right there; those are skipped in Firefox, the rest compared exactly
          const exact = [pay, pay * m, pay * m - P].map(v => v * 100);
          const decidable = c => c < 2 ** 24 && Math.abs((c % 1) - 0.5) > c * 2 ** -20;
          for (let k = 0; k < 3; k++) {
            if (t.engine === 'firefox' && !decidable(exact[k])) { skipped++; continue; }
            n++;
            if (Math.abs(got[k] - want[k]) > 1e-9) bad.push(`${P} ${R}% ${Y}y ${['pay', 'total', 'interest'][k]}: ${got[k]} want ${want[k]}`);
          }
        }
    if (skipped) t.skip(`${skipped} values`, 'Firefox: 32-bit floats can\'t decide these cents (past 2^24, or at a half-cent)');
    t.ok('payments, totals and interest to the cent', !bad.length, bad.slice(0, 3).join('; ') || `${n} values`);
  },
};
