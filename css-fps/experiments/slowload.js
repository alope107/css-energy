// slowload.js page.html [slot] [pause ms]: the page served in two parts (lib.js openParts: the parser stops `slot`
// slots into the gun wheel, default 150 of 600, for `pause` ms, as on a slow network or a loaded machine), logging the
// gun wheel's scrollTop and the gun (WP) per frame for 3 s, then one notch: gun 0 at load and 1 after it, PASS/FAIL.
// (Before 2026-12-06 the gun changed at load: ui.css .gw>.ext.) smoke.js's `load` check is the short form.
const L = require('../tools/lib.js');
(async () => {
  const [page, slot = 150, pause = 500] = process.argv.slice(2);
  const t = await L.openParts(page, +slot, +pause), p = t.p;
  const log = await p.evaluate(() => new Promise(res => { const ls = getComputedStyle(document.getElementById('LS')), gw = document.querySelector('.gw'); const out = []; const t0 = performance.now();
    const f = () => { out.push([Math.round(performance.now() - t0), gw.scrollTop, +ls.getPropertyValue('--WP')]); if (performance.now() - t0 < 3000) requestAnimationFrame(f); else res(out); }; f(); }));
  await L.wheel(t, 100); await p.waitForTimeout(500);
  const after = await p.evaluate(() => [document.querySelector('.gw').scrollTop, +getComputedStyle(document.getElementById('LS')).getPropertyValue('--WP')]);
  console.log(`split at slot ${slot}, ${pause} ms: [ms, scrollTop, WP] ${JSON.stringify(log.filter((q, k, a) => !k || q.slice(1).join() !== a[k - 1].slice(1).join()))}; after a notch: scrollTop ${after[0]}, WP ${after[1]}`);
  const ok = log[log.length - 1][2] === 0 && after[1] === 1;
  console.log(ok ? 'PASS gun 0 at load, 1 after a notch' : 'FAIL');
  await t.b.close(); process.exit(ok ? 0 : 1);
})();
