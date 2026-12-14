// snap.js page.html out.png [wait ms] [w h]: one screenshot (harness only)
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const [page, out, wait = 600, w = 900, h = 600] = process.argv.slice(2);
  const b = await B.launch();
  const p = await B.open(b, page, {viewport: {width: +w, height: +h}});
  await p.waitForTimeout(+wait);
  await p.screenshot({path: out});
  await b.close();
})();
