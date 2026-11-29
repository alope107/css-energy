// typekeys.js: a text input inside the page's button: does Space still hold the button :active, do typed keys reach
// the input (pattern -> :valid), do the arrows still scroll, where does a click leave the focus (harness only)
const B = require('../../shared/js/browser.js').profile('physics');
const VK = {' ': 32, '1': 49, '2': 50, w: 87, a: 65, ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39, Enter: 13};
(async () => {
  const b = await B.launch(); const p = await B.open(b, 'experiments/typekeys.html');
  const cdp = await p.context().newCDPSession(p);
  const code = k => k === ' ' ? 'Space' : /^\d$/.test(k) ? 'Digit' + k : k.length === 1 ? 'Key' + k.toUpperCase() : k;
  const key = (type, k, rep = false) => cdp.send('Input.dispatchKeyEvent', {type, key: k, code: code(k), windowsVirtualKeyCode: VK[k], autoRepeat: rep,
    text: type === 'keyDown' && k.length === 1 ? k : undefined});
  const st = () => p.evaluate(() => ({active: [...document.querySelectorAll(':active')].map(e => e.id || e.tagName).join(',') || '-',
    focus: document.activeElement.id || document.activeElement.tagName, value: JSON.stringify(kb.value), valid: kb.matches(':valid'), scroll: [scrollX, scrollY]}));
  await p.waitForTimeout(300);
  console.log('start', await st());
  const isText = k => k.length === 1;
  for (const k of [' ', '1', '2', 'w', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Enter']) {
    await key(isText(k) ? 'keyDown' : 'rawKeyDown', k); await p.waitForTimeout(200);
    const a = await st();
    await key(isText(k) ? 'keyDown' : 'rawKeyDown', k, true); await p.waitForTimeout(200);
    const r = await st();
    await key('keyUp', k); await p.waitForTimeout(250);
    const u = await st();
    console.log(JSON.stringify(k).padEnd(12), 'down', JSON.stringify(a), '\n             repeat', JSON.stringify(r), '\n             up', JSON.stringify(u));
  }
  // a click on a cell inside <label for=kb> and on one outside it
  for (const [x, y, n] of [[200, 200, 'label cell'], [500, 200, 'plain cell']]) {
    await p.mouse.move(x, y); await p.mouse.down(); await p.waitForTimeout(100);
    const d = await st(); await p.mouse.up(); await p.waitForTimeout(100);
    console.log(n, 'pressed', JSON.stringify(d), 'released', JSON.stringify(await st()));
    await key('keyDown', '1'); await key('keyUp', '1'); await p.waitForTimeout(100);
    console.log('   then 1 ->', JSON.stringify(await st()));
    await p.evaluate(() => kb.focus());
  }
  await b.close();
})();
