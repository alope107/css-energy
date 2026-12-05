// probe.js (harness only): drags in probe.html's viewport-sized resize corner and prints what CSS sees.
// node experiments/resize-look/probe.js   (Playwright's --hide-scrollbars must be off: hidden scrollbars give a 15 px corner)
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch({ignoreDefaultArgs: ['--hide-scrollbars']});
  const p = await B.open(b, __dirname + '/probe.html', {viewport: {width: 960, height: 540}});
  const see = () => p.evaluate(() => { const v = getComputedStyle(document.getElementById('v')), g = document.getElementById('g');
    return {dx: v.getPropertyValue('--dx'), dy: v.getPropertyValue('--dy'), cube: getComputedStyle(document.querySelector('.cube')).transform.slice(0, 40),
            active: g.matches(':active'), inline: g.style.cssText}; });
  console.log('start      ', await see());
  await p.mouse.move(300, 300); await p.mouse.down();
  await p.mouse.move(500, 250, {steps: 10}); console.log('drag +200-50', await see());
  await p.mouse.move(-800, 900, {steps: 10}); console.log('outside    ', await see());
  await p.mouse.up(); console.log('released   ', await see());
  await p.mouse.move(700, 100); await p.mouse.down(); await p.mouse.move(800, 100, {steps: 5}); await p.mouse.up();
  console.log('2nd drag +100 elsewhere', await see());
  await b.close();
})();
