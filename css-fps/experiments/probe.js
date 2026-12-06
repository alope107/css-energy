// probe.js page.html prop... : computed values of custom properties on #LS / #LT (ID=…) after WAIT ms, a few frames apart
const L = require('../tools/lib.js');
(async () => {
  const [page, ...props] = process.argv.slice(2);
  const t = await L.open(page, process.env.TOUCH ? {page: {viewport: {width: 915, height: 412}, deviceScaleFactor: 1, isMobile: true, hasTouch: true}} : {});
  await t.p.waitForTimeout(+(process.env.WAIT || 3000));
  for (let k = 0; k < 3; k++) {
    console.log(JSON.stringify(await t.p.evaluate(([id, props]) => { const cs = getComputedStyle(document.getElementById(id)); return Object.fromEntries(props.map(p => [p, cs.getPropertyValue('--' + p)])); }, [process.env.ID || 'LS', props])));
    await t.p.waitForTimeout(200);
  }
  await t.b.close();
})();
