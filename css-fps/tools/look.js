// look.js page.html out.png [ms]: load the page, wait, print the state from #LS and save a screenshot
const B = require('../../shared/js/browser.js').profile('physics');
(async () => {
  const [page, png, ms] = [process.argv[2], process.argv[3] || 'look.png', +(process.argv[4] || 1500)];
  const b = await B.launch();
  const p = await B.open(b, page, {viewport: {width: 960, height: 540}});
  p.on('console', m => console.log('console:', m.text()));
  await p.waitForTimeout(ms);
  console.log(JSON.stringify(await p.evaluate(() => {
    const s = getComputedStyle(document.getElementById('LS')), v = n => s.getPropertyValue('--' + n).trim();
    return {scroll: [scrollX, scrollY], player: ['X0', 'Y0', 'Z0'].map(v), yaw: v('yaw'), YO: v('YO'), GI: v('GI'), WP: v('WP'),
            A: ['PAs', 'PAx', 'PAy', 'PAz'].map(v), B: ['PBs', 'PBx', 'PBy', 'PBz'].map(v), box1: ['X1', 'Y1', 'Z1'].map(v), box3: ['X3', 'Y3', 'Z3'].map(v), SC3: v('SC3')};
  })));
  await p.screenshot({path: png});
  await b.close();
})();
