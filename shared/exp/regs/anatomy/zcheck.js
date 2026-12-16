// zcheck.js page.html: the injected --ZZ<r> counters (inject.py) advance by passes x ((r % 7) + 1) per frame
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => { const b = await B.launch(); const p = await b.newPage({ viewport: { width: 1000, height: 800 } });
  await p.goto('file://' + require('path').resolve(process.argv[2])); await p.waitForTimeout(1500);
  console.log(process.argv[2], await p.evaluate(() => new Promise(res => {
    const K = [...document.querySelectorAll('[id^=zr]')].length * 2;
    const rd = () => { const c = getComputedStyle(document.getElementById('LW')); return [...Array(K).keys()].map(r => +c.getPropertyValue('--ZZ' + r)); };
    requestAnimationFrame(() => { const a = rd(); requestAnimationFrame(() => { const z = rd(); const d = a.map((x, r) => Math.round(z[r] - x + 10000) % 1000);
      const k = d[0]; let ok = 0; d.forEach((v, r) => { if (v === (k * ((r % 7) + 1)) % 1000) ok++; }); res(`K=${K} passes/frame=${k} ok ${ok}/${K}`); }); });
  })));
  await b.close(); })();
