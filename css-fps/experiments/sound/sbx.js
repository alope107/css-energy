// sbx.js url: in a sandboxed (opaque-origin) iframe, served WITHOUT Access-Control-Allow-Origin: does the sound play
// as a media document (f1), as <audio src=http> in an HTML page (f2), as <audio src=data:> (f3)?
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch({extraArgs: ['--autoplay-policy=document-user-activation-required']});
  const p = await b.newPage(); const msgs = []; p.on('console', m => msgs.push(m.text().slice(0, 90)));
  await p.goto(process.argv[2], {waitUntil: 'commit'}); await p.waitForTimeout(500); await p.mouse.click(300, 300);
  for (const c of ['c1', 'c2', 'c3']) {
    msgs.length = 0; await p.evaluate(c => document.getElementById(c).checked = true, c); await p.waitForTimeout(600);
    const st = await Promise.all(p.frames().slice(1).map(f => Promise.race([new Promise(r => setTimeout(() => r('t/o'), 300)),
      f.evaluate(() => { const v = document.querySelector('video,audio'); return v ? `${location.pathname.split('/').pop().slice(0, 12)} ${v.paused ? 'paused' : 'playing'} ${v.currentTime.toFixed(2)}` : '-'; }).catch(e => 'err')])));
    console.log(c, st.join(' | '), msgs.length ? '; console: ' + msgs.join(' / ') : '');
  }
  await b.close();
})();
