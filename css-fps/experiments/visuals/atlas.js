// atlas.js page.html out.png w h: screenshot with a transparent background (the sprite atlas; harness only)
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const [page, out, w, h] = process.argv.slice(2);
  const b = await B.launch();
  const p = await B.open(b, page, {viewport: {width: +w, height: +h}});
  await p.waitForTimeout(500);
  await p.screenshot({path: out, omitBackground: true});
  await b.close();
})();
