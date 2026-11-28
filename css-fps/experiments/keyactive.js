// which focused elements are :active while a key is held, and what accesskey does (harness only)
const B = require('../../shared/js/browser.js').profile('physics');
const VK = {' ': 32, Enter: 13, w: 87, e: 69, d: 68, ArrowUp: 38};
(async () => {
  const b = await B.launch(); const p = await B.open(b, 'experiments/keyactive.html');
  const cdp = await p.context().newCDPSession(p);
  const key = (type, k, mods = 0, rep = false) => cdp.send('Input.dispatchKeyEvent', {type, key: k, code: k === ' ' ? 'Space' : k.length === 1 ? 'Key' + k.toUpperCase() : k,
    windowsVirtualKeyCode: VK[k], modifiers: mods, autoRepeat: rep, text: k.length === 1 && !mods ? k : undefined});
  const act = () => p.evaluate(() => [...document.querySelectorAll(':active')].map(e => e.id || e.tagName).join(',') || '-');
  for (const id of ['bt', 'cb', 'rg', 'sl', 'su', 'an', 'dv', 'tx']) {
    const row = [];
    for (const k of [' ', 'Enter', 'w', 'ArrowUp']) {
      await p.evaluate(id => { document.getElementById(id).focus(); }, id);
      await key('keyDown', k); await p.waitForTimeout(150);
      const a1 = await act();
      await key('keyDown', k, 0, true); await p.waitForTimeout(150);   // an autorepeat
      const a2 = await act();
      await key('keyUp', k); await p.waitForTimeout(80);
      row.push(`${k === ' ' ? 'Space' : k}: ${a1}/${a2}/${await act()}`);
      await p.evaluate(() => { if (location.hash) history.replaceState(null, '', location.pathname); });
    }
    console.log(id.padEnd(3), row.join('  '));
  }
  // accesskey: Alt (Linux) + w (label -> checkbox), e (button), d (radio); held, with a repeat
  await p.evaluate(() => { document.activeElement.blur(); window.clicks = 0; document.addEventListener('click', () => window.clicks++, true); });
  for (const k of ['w', 'e', 'd']) {
    await key('rawKeyDown', 'Alt', 1);
    await key('rawKeyDown', k, 1); await p.waitForTimeout(150);
    const a1 = await act();
    await key('rawKeyDown', k, 1, true); await p.waitForTimeout(150);
    const a2 = await act();
    await key('keyUp', k, 1); await key('keyUp', 'Alt', 0);
    console.log(`accesskey ${k}: active while held ${a1}/${a2}; clicks so far ${await p.evaluate(() => window.clicks)}; cb2 ${await p.evaluate(() => cb2.checked)} ar ${await p.evaluate(() => ar.checked)} focus ${await p.evaluate(() => document.activeElement.id)}`);
  }
  await b.close();
})();
