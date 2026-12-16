// diag.js page.html [ms...] — background colours of .ind boxes at the given times (BROWSER=firefox|webkit)
const { launch } = require('/workspaces/css-energy/css-physics/tools/lib/physics.js');
const { fileUrl } = require('/workspaces/css-energy/shared/js/browser.js');
(async () => {
  const [pg, ...ts] = process.argv.slice(2);
  const b = await launch(); const p = await b.newPage(); await p.goto(fileUrl(pg)); let t = 0;
  for (const w of (ts.length ? ts : ['100', '1000', '3000']).map(Number)) { await p.waitForTimeout(w - t); t = w;
    console.log(String(w).padStart(5), 'ms:', await p.evaluate(() => [...document.querySelectorAll(".ind")].map(e => { const c = getComputedStyle(e).backgroundColor; return c === 'rgb(0, 128, 0)' ? 'green' : c === 'rgb(255, 0, 0)' ? 'RED' : c; }).join(' '))); }
  await b.close();
})();
