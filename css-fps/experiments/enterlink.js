// enterlink.js: the page's focus on a link inside the button (harness only). Space's keydown should still bubble to the
// button (held :active); Enter activates the link, whose simulated click resets only the link's :active, so Space's
// hold survives it; the link's target sits ahead of its own scroller's offset, so each Enter scrolls that scroller
// further (a counter CSS can read); a click on the grid (a label for a disabled checkbox) must not follow the link,
// and must leave the focus on the link; the arrows must still scroll the page
const B = require('../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const p = await B.open(b, 'experiments/enterlink.html');
  const cdp = await p.context().newCDPSession(p);
  const st = () => p.evaluate(() => ({focus: document.activeElement.id, js: jw.scrollTop, jl: Math.round(jl.getBoundingClientRect().top), hover: [...document.querySelectorAll('.gr>i:hover')].map(e => e.id).join(), scroll: [scrollX, scrollY], hash: location.hash, hist: history.length,
    active: [...document.querySelectorAll(':active')].map(e => e.id || e.tagName).join(',') || '-'}));
  const send = (type, key, code, vk, text) => cdp.send('Input.dispatchKeyEvent', {type, key, code, windowsVirtualKeyCode: vk, text});
  const enter = async () => { await send('keyDown', 'Enter', 'Enter', 13, '\r'); await send('keyUp', 'Enter', 'Enter', 13); await p.waitForTimeout(150); };
  await p.waitForTimeout(400);
  console.log('start      ', JSON.stringify(await st()));
  for (let k = 0; k < 3; k++) { await enter(); console.log('Enter      ', JSON.stringify(await st())); }
  await send('keyDown', ' ', 'Space', 32, ' '); await p.waitForTimeout(150);
  console.log('Space down ', JSON.stringify(await st()));
  await enter(); console.log('  + Enter  ', JSON.stringify(await st()));
  await send('keyUp', ' ', 'Space', 32); await p.waitForTimeout(150);
  console.log('Space up   ', JSON.stringify(await st()));
  await p.mouse.move(300, 200); await p.mouse.down(); await p.waitForTimeout(100);
  console.log('mouse down ', JSON.stringify(await st()));
  await p.mouse.up(); await p.waitForTimeout(150);
  console.log('mouse up   ', JSON.stringify(await st()));
  await enter(); console.log('Enter      ', JSON.stringify(await st()));
  for (const k of [['ArrowDown', 40], ['ArrowRight', 39]]) { await send('rawKeyDown', k[0], k[0], k[1]); await send('keyUp', k[0], k[0], k[1]); await p.waitForTimeout(300); console.log(k[0].padEnd(11), JSON.stringify(await st())); }
  await b.close();
})();
