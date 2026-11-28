// wide.js page.html: a 1400x800 window (letterboxed arena): are the weapon slots over the bar, and does a slot work?
const L = require('../tools/lib.js');
(async () => {
  const t = await L.open(process.argv[2], {viewport: {width: 1400, height: 800}});
  await t.p.waitForTimeout(1500);
  console.log(await t.p.evaluate(() => ['.arena', '.slot.sl2', '.bar>.wp2'].map(s => { const r = document.querySelector(s).getBoundingClientRect(); return s + ' ' + [r.left, r.top, r.width, r.height].map(Math.round); }).join('\n')));
  await L.press(t, '.slot.sl2'); await t.p.waitForTimeout(300);
  console.log('weapon', (await L.state(t.p, ['WP'])).WP);
  await t.p.screenshot({path: 'out/wide.png'});
  await t.b.close();
})();
