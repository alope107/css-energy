// lazy.js url: does a lazy iframe of a sound load (and play) only when CSS brings it into view? Over HTTP yes, each once;
// from file:// all load at once. node experiments/sound/lazy.js http://localhost:<port>/css-fps/experiments/sound/lazy.html
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch({ extraArgs: ['--autoplay-policy=document-user-activation-required'] });
  const p = await b.newPage();
  await p.goto(process.argv[2] || 'file://' + __dirname + '/lazy.html', { waitUntil: 'commit' }); console.error('committed');
  const cdp = await p.context().newCDPSession(p); await cdp.send('Media.enable');
  const plays = []; cdp.on('Media.playerEventsAdded', e => e.events.forEach(q => /kPlay"|kEnded/.test(q.value) && plays.push(JSON.parse(q.value).event)));
  const state = async () => (await Promise.all(p.frames().slice(1).map(f => Promise.race([new Promise(r => setTimeout(() => r('t/o'), 1000)), f.evaluate(() => { const v = document.querySelector('video'); return v ? (v.paused ? 'P' : 'playing') + v.currentTime.toFixed(2) : '-'; }).catch(() => 'x')])))).join(' ');
  await p.waitForTimeout(500);
  console.log('load:', p.frames().length - 1, 'frames', await state());
  await p.mouse.click(300, 300);                       // sticky activation, off every control
  for (const c of ['c0', 'c1', 'd0', 'c2', 'd1']) {
    plays.length = 0;
    await p.evaluate(c => document.getElementById(c).checked = true, c);
    await p.waitForTimeout(300);
    console.log(c, 'shown:', p.frames().length - 1, 'frames', await state(), plays.join(','));
  }
  await b.close();
})();
