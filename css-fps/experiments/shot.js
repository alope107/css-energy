const B = require('../../../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch();
  for (const f of process.argv.slice(2)) {
    const p = await B.open(b, f, {viewport:{width:960,height:540}});
    await p.waitForTimeout(300);
    await p.screenshot({path: f.replace('.html', '.png')});
    await p.close();
  }
  await b.close();
})();
