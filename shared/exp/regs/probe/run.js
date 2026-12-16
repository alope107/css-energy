const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const p = await b.newPage();
  await p.goto('file://' + process.argv[2]);
  for (let i = 0; i < 6; i++) {
    const r = await p.evaluate(() => new Promise(res => requestAnimationFrame(() => {
      const s = getComputedStyle(document.getElementById('L0'));
      res(['--x0','--x1','--x2'].map(n => s.getPropertyValue(n)).join(' '));
    })));
    console.log(r); await p.waitForTimeout(500);
  }
  await b.close();
})();
