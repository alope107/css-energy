// probe.js: does CSS showing an <embed>/<object>/<iframe> of a sound again replay it? No: Blink keeps the frame (one player each,
// created at load). node experiments/sound/probe.js [autoplay-policy]
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const pol = process.argv[2] || 'document-user-activation-required';
  const b = await B.launch({ extraArgs: ['--autoplay-policy=' + pol] });
  const p = await B.open(b, __dirname + '/probe.html');
  const reqs = []; p.on('request', r => reqs.push(r.url().split('/').pop()));
  const cdp = await p.context().newCDPSession(p);
  await cdp.send('Media.enable'); const ev = [];
  cdp.on('Media.playerPropertiesChanged', e => e.properties.forEach(q => q.name.match(/kFrameUrl|kIsVideo|kPlaying|kPause|kEnded/i) || 0));
  cdp.on('Media.playerEventsAdded', e => e.events.forEach(q => ev.push(e.playerId.slice(0, 6) + ' ' + q.value)));
  const media = async () => Promise.all(p.frames().slice(1).map(f => f.evaluate(() => { const v = document.querySelector('video,audio'); return v ? `${v.paused ? 'paused' : 'playing'} t=${v.currentTime.toFixed(2)}` : 'no media'; }).catch(e => 'err')));
  await p.mouse.click(5, 5);            // a user activation (ticks c1? no: at 5,5 is c1's box) -> uncheck after
  await p.evaluate(() => 0);
  for (const [c, e] of [['c1', 'embed'], ['c2', 'object'], ['c3', 'iframe'], ['c4', 'embed visibility']]) {
    for (let k = 0; k < 3; k++) {
      const n = reqs.length; ev.length = 0;
      await p.evaluate(c => document.getElementById(c).checked = true, c);   // harness flips the CSS state
      await p.waitForTimeout(400);
      const on = await media();
      await p.evaluate(c => document.getElementById(c).checked = false, c);
      await p.waitForTimeout(200);
      console.log(`${e} show #${k}: frames ${p.frames().length - 1} [${on}] requests +${reqs.length - n} events ${[...new Set(ev)].join('; ')}`);
    }
  }
  await b.close();
})();
