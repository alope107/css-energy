// look.js page.html out-prefix [scene]: screenshots of css-physics's odd page at 0.6, 2.5 and 6 s (harness only)
const {launch, open} = require('../../tools/lib/physics');
(async () => {
  const [f, out, sc] = process.argv.slice(2);
  const b = await launch(), p = await open(b, f, {viewport: {width: 1100, height: 800}});
  if (sc) { const r = await p.locator(`#lb-${sc}`).boundingBox(); await p.mouse.move(r.x + 5, r.y + 5); await p.mouse.down(); await p.waitForTimeout(150); await p.mouse.up(); }
  let t = 0;
  for (const at of [600, 2500, 6000]) { await p.waitForTimeout(at - t); t = at; await p.screenshot({path: `${out}-${at}.png`}); }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
