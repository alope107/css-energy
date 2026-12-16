// frames.js page.html [n=8] [regs=6] — print --kc and --x0..--x<regs-1> (read on #LK) in n consecutive rAFs.
const { launch } = require('/workspaces/css-energy/css-physics/tools/lib/physics.js');
const { fileUrl } = require('/workspaces/css-energy/shared/js/browser.js');
(async () => {
  const [pg, n = '8', regs = '6'] = process.argv.slice(2);
  const b = await launch(); const p = await b.newPage(); await p.goto(fileUrl(pg)); await p.waitForTimeout(1000);
  const r = await p.evaluate(async ([n, regs]) => { const o = []; for (let f = 0; f < n; f++) { await new Promise(r => requestAnimationFrame(r));
    const c = getComputedStyle(document.getElementById('LK')); o.push([c.getPropertyValue('--kc'), ...[...Array(regs).keys()].map(i => c.getPropertyValue('--x' + i))].map(s => s.trim()).join(' ')); } return o; }, [+n, +regs]);
  console.log(r.join('\n')); await b.close();
})();
