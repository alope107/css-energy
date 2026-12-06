// regcount.js page.html: median style pass (ms) over 1.5 s (pages from experiments/regcount.py)
const B = require('../../shared/js/browser.js').profile('physics');
const T = require('../../shared/js/trace.js');
(async () => {
  const browser = await B.launch(); const page = await B.open(browser, process.argv[2]);
  await page.waitForTimeout(800);
  const {events} = await T.record(page, {}, () => page.waitForTimeout(1500));
  console.log(`pass ${T.median(T.durations(events, 'UpdateLayoutTree')).toFixed(3)}`);
  await browser.close();
})();
