// count.js page.html [frames=40] [waitMs=600] — correctness of a gen.py page (lk=1): every register advances once per
// pass, all registers in step, no cross-talk. Phase A reads --kc and every --k<i> in each rAF; phase B reads only at the
// ends of a window of `frames` rAFs (no forced style in between) and compares the advance with the frame count.
// BROWSER=firefox|webkit through css-physics's launcher. Prints one JSON line.
const { launch } = require('/workspaces/css-energy/css-physics/tools/lib/physics.js');
const { fileUrl } = require('/workspaces/css-energy/shared/js/browser.js');
(async () => {
  const [pg, F = '40', wait = '600'] = process.argv.slice(2);
  const b = await launch(); const p = await b.newPage({ viewport: { width: 400, height: 300 } });
  await p.goto(fileUrl(pg)); await p.waitForTimeout(+wait);
  const r = await p.evaluate(async F => {
    const P = JSON.parse(document.getElementById('params').textContent);
    const lk = document.getElementById('LK');
    const read = () => { const c = getComputedStyle(lk); const k = [+c.getPropertyValue('--kc')]; for (let i = 0; i < P.R; i++) k.push(+c.getPropertyValue('--k' + i)); return k; };
    const raf = () => new Promise(r => requestAnimationFrame(r));
    // phase A
    const A = []; for (let f = 0; f < F; f++) { await raf(); A.push(read()); }
    let skew = 0, frac = 0, nan = 0; const dA = [];
    for (let f = 0; f < A.length; f++) {
      const k = A[f], k0 = k[1];
      for (let i = 1; i < k.length; i++) { if (Number.isNaN(k[i])) nan++; else { if (Math.abs(k[i] - Math.round(k[i])) > 1e-3) frac++; if (Math.abs(k[i] - k0) > 1e-3) skew++; } }
      if (f) dA.push(+(k[1] - A[f - 1][1]).toFixed(3));
    }
    const dC = A.slice(1).map((k, f) => +(k[0] - A[f][0]).toFixed(3));
    // phase B
    await raf(); const k0 = read(); const t0 = performance.now();
    for (let f = 0; f < F; f++) await raf();
    const k1 = read(); const ms = performance.now() - t0;
    const kSkewB = k1.slice(1).filter(v => Math.abs(v - k1[1]) > 1e-3).length;
    const hist = a => a.reduce((h, v) => (h[v] = (h[v] || 0) + 1, h), {});
    return { R: P.R, form: P.form, K: P.K, mode: P.mode, A: { regDeltaPerFrame: hist(dA), clockDeltaPerFrame: hist(dC), skewed: skew, fractional: frac, nan },
             B: { frames: F, ms: +ms.toFixed(0), regAdvance: +(k1[1] - k0[1]).toFixed(3), clockAdvance: +(k1[0] - k0[0]).toFixed(3), skewed: kSkewB,
                  sample: k1.slice(0, 6) } };
  }, +F);
  console.log(JSON.stringify({ page: pg.split('/').pop(), browser: ['firefox', 'webkit'].includes(process.env.BROWSER) ? process.env.BROWSER : 'chromium', ...r }));
  await b.close();
})();
