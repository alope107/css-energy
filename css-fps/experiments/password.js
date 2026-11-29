// password.js: what a focused password field inside the page's button shows CSS (harness only): Space's hold on the
// button, the typed text's width (masked: one disc per character), a pattern's validity, and the arrow keys (do they
// still scroll the page with the field empty, the caret at the end, the caret at the start?)
const B = require('../../shared/js/browser.js').profile('physics');
const VK = {' ': 32, e: 69, w: 87, a: 65, ArrowLeft: 37, ArrowRight: 39, ArrowUp: 38, ArrowDown: 40, Enter: 13, Backspace: 8};
(async () => {
  const b = await B.launch(); const p = await B.open(b, 'experiments/password.html');
  const cdp = await p.context().newCDPSession(p);
  const key = async (k) => { const t = k.length === 1;
    await cdp.send('Input.dispatchKeyEvent', {type: t ? 'keyDown' : 'rawKeyDown', key: k, code: k === ' ' ? 'Space' : t ? 'Key' + k.toUpperCase() : k, windowsVirtualKeyCode: VK[k], text: t ? k : undefined});
    await p.waitForTimeout(120);
    const mid = await st();
    await cdp.send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code: k === ' ' ? 'Space' : t ? 'Key' + k.toUpperCase() : k, windowsVirtualKeyCode: VK[k]});
    await p.waitForTimeout(250); return mid; };
  const st = () => p.evaluate(() => ({w: Math.round(pw.getBoundingClientRect().width * 10) / 10, kx: Math.round(parseFloat(getComputedStyle(rd).getPropertyValue('--pw')) * 10) / 10,
    valid: pw.matches(':valid'), len: pw.value.length, caret: pw.selectionStart, scroll: [scrollX, scrollY], focus: document.activeElement.id,
    active: [...document.querySelectorAll(':active')].map(e => e.id || e.tagName).join(',') || '-'}));
  await p.waitForTimeout(400);
  console.log('start            ', JSON.stringify(await st()));
  for (const k of ['ArrowRight', 'ArrowDown', 'w', 'a', 'e', 'ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowLeft', 'ArrowLeft', 'ArrowLeft', 'ArrowUp', 'Backspace', ' ', 'Enter']) {
    const mid = await key(k);
    console.log(JSON.stringify(k).padEnd(13), 'held', mid.active.padEnd(4), 'after', JSON.stringify(await st()));
  }
  await b.close();
})();
