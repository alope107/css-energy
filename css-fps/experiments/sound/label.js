// label.js url: clicks on a <label for=hidden-submit> inside the focused #app: focus, #app's popover, the gate's
// loads, and whether / when it plays (from mouse up to the sound's start), with the iframe sized 1 (none), 2 (A), 3 (B)
const B = require('../../../shared/js/browser.js').profile('physics');
const timeout = (ms, v) => new Promise(r => setTimeout(() => r(v), ms));
(async () => {
  const b = await B.launch({extraArgs: ['--autoplay-policy=document-user-activation-required']});
  const p = await b.newPage(); const msgs = []; p.on('console', m => msgs.push(m.text().slice(0, 100)));
  await p.goto(process.argv[2]);
  let gates = 0; p.on('framenavigated', f => /g\.html/.test(f.url()) && gates++);
  const st = () => p.evaluate(() => `focus=${document.activeElement.id || document.activeElement.tagName} popover=${document.getElementById('jp').matches(':popover-open')}`);
  const playing = async () => { for (const f of p.frames()) { if (!/[ab]\.html/.test(f.url())) continue;
    const ct = await Promise.race([timeout(100, null), f.evaluate(() => { const a = document.querySelector('audio'); return a && !a.paused && a.currentTime > 0 ? [location.pathname.split('/').pop(), a.currentTime] : null; }).catch(() => null)]);
    if (ct) return ct; } return null; };
  for (const [name, w, x] of [['none', null, 50], ['A', 'wa', 150], ['B', 'wb', 150], ['A again', 'wa', 50], ['tile (inner label), A', 'wa', 350]]) {
    await p.evaluate(() => { wa.checked = wb.checked = false; });
    if (w) await p.evaluate(w => document.getElementById(w).checked = true, w);
    await p.mouse.move(x, 50); await p.mouse.down(); await p.waitForTimeout(100);
    gates = 0; msgs.length = 0; const t0 = Date.now(); await p.mouse.up();
    let got = null; while (!got && Date.now() - t0 < 1000) got = await playing();
    const ms = got ? Date.now() - t0 - Math.round(got[1] * 1000) : null;
    await p.waitForTimeout(Math.max(0, 1100 - (Date.now() - t0)));
    console.log(`${name}: ${await st()}; gate loads ${gates}; ${got ? `${got[0]} started +${ms} ms after mouse up` : 'nothing played'}${msgs.length ? '; console: ' + msgs.join(' / ') : ''}`);
  }
  await p.keyboard.press('Enter'); await p.waitForTimeout(300);
  console.log(`Enter: ${await st()}; gate loads ${gates}`);
  await b.close();
})();
