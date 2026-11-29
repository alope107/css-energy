// bankp.js url: a sandboxed bank page shows object 1, 2, 3 as its parent widens it: does each play?
const B = require('../../../shared/js/browser.js').profile('physics');
const timeout = (ms, v) => new Promise(r => setTimeout(() => r(v), ms));
(async () => {
  const b = await B.launch({extraArgs: ['--autoplay-policy=' + (process.argv[3] || 'document-user-activation-required')]});
  const p = await b.newPage(); await p.goto(process.argv[2]); await p.waitForTimeout(300); await p.mouse.click(400, 300);
  for (const c of ['c1', 'c2', 'c3']) {
    await p.evaluate(c => document.getElementById(c).checked = true, c); await p.waitForTimeout(700);
    const st = await Promise.all(p.frames().filter(f => /a\.html/.test(f.url())).map(f => Promise.race([timeout(300, 't/o'), f.evaluate(() => { const a = document.querySelector('audio'); return (a.paused ? 'paused ' : 'playing ') + a.currentTime.toFixed(2); })])));
    console.log(c, st.join(' | '));
  }
  await b.close();
})();
