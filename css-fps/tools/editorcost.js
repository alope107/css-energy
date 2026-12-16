// editorcost.js: the level editor's style cost per pointer move while dragging (a ball, then a block's ✥ knob, back and
// forth over the floor), from Blink's RecalcStyleDuration: prints `movems <ms per move>`.
//   node tools/editorcost.js [out/editor.html] [moves=120]
// A/B, interleaved: node ../shared/js/ab.js -p movems 'node tools/editorcost.js {}' a.html b.html
const B = require('../../shared/js/browser.js').profile('physics');
const PAGE = process.argv[2] || 'out/editor.html', MOVES = +(process.argv[3] || 120);
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const b = await B.launch();
  const p = await B.open(b, PAGE, {viewport: {width: 1500, height: 900}});
  const cdp = await p.context().newCDPSession(p);
  await cdp.send('Performance.enable');
  await sleep(500);
  const ctr = s => p.$eval(s, e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
  const style = async () => (await cdp.send('Performance.getMetrics')).metrics.find(m => m.name === 'RecalcStyleDuration').value;
  const frame = () => p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  let total = 0, n = 0;
  async function drag(from, a, z) {
    await p.mouse.move(...from); await p.mouse.down(); await p.mouse.move(from[0] + 3, from[1] + 3); await frame();
    const s0 = await style();
    for (let k = 0; k < MOVES; k++) {
      const t = (k % 40) / 40, u = Math.floor(k / 40) % 2 ? 1 - t : t;     // back and forth between a and z
      await p.mouse.move(a[0] + (z[0] - a[0]) * u, a[1] + (z[1] - a[1]) * u); await frame();
    }
    total += await style() - s0; n += MOVES;
    await p.mouse.up(); await frame();
  }
  await drag(await ctr('.ob3.q5 .ball'), await ctr('.fl .r6 .c6'), await ctr('.fl .r22 .c22'));
  await p.mouse.click(...await ctr('.b0 .f.fz')); await frame();
  await drag(await ctr('.b0 .hm'), await ctr('.fl .r20 .c4'), await ctr('.fl .r8 .c20'));
  console.log(`movems ${(total / n * 1000).toFixed(3)}`);
  await b.close();
})();
