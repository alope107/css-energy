// ripframes.js: shoot portal A, then pause its ripple (and opening) animations at fixed times and screenshot each:
// deterministic frames of the birth (harness only).   node experiments/ripframes.js page.html [prefix] [ms,ms,...]
const L = require('../tools/lib.js');
(async () => {
  const [src, pre = 'out/rf', times = '100,300,600,750,850'] = process.argv.slice(2);
  const t = await L.open(src, {viewport: {width: 1920, height: 1080}});
  await t.p.mouse.move(960, 540); await t.p.waitForTimeout(1500);
  await L.press(t, '.gr .q1'); await t.p.waitForTimeout(300);
  const [x, y] = await L.aim(t, [-330, -160, -560]); await t.p.mouse.move(x, y); await t.p.waitForTimeout(300);
  await t.p.mouse.down(); await t.p.waitForTimeout(60); await t.p.mouse.up();
  await t.p.waitForFunction(() => document.getAnimations().some(a => a.animationName === 'rip1'), null, {timeout: 5000});
  for (const ms of times.split(',').map(Number)) {
    await t.p.evaluate(ms => document.getAnimations().forEach(a => { if (/^(rip|popen|pgrow)1$/.test(a.animationName)) { a.pause(); a.currentTime = ms; } }), ms);
    await t.p.waitForTimeout(250);
    await t.p.screenshot({path: `${pre}-${ms}.png`});
  }
  console.log('done');
  await t.b.close();
})();
