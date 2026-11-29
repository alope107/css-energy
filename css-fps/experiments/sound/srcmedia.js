// srcmedia.js url: does <audio><source media> pick its source by the iframe's size? (10 px: none, 20 px: A, 30 px: B)
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch({extraArgs: ['--autoplay-policy=no-user-gesture-required']}); const p = await b.newPage();
  await p.goto(process.argv[2]); await p.waitForTimeout(800);
  for (const f of p.frames().slice(1)) console.log(await f.evaluate(() => { return [...document.querySelectorAll('audio')].map(a => `width ${innerWidth}: src ${a.currentSrc.split('/').pop() || '(none)'} ${a.paused ? 'paused' : 'playing'} ns${a.networkState}`).join(' || '); }));
  await b.close();
})();
