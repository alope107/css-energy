// enterwheel.js: with the page's button focused (harness only): Enter clicks it, which toggles a manual popover
// (popovertarget), CSS's one bit for a key the button can't otherwise see; does Space's release or a mouse click on
// the grid toggle it too; does Enter flash :active? And the wheel over the grid (its own snapping scroller, the cells
// sticky) moves only it, while the arrow keys still scroll the page; does the hover still follow the pointer?
const B = require('../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const p = await B.open(b, 'experiments/enterwheel.html');
  const cdp = await p.context().newCDPSession(p);
  const st = () => p.evaluate(() => ({open: jp.matches(':popover-open'), focus: document.activeElement.id, scroll: [scrollX, scrollY], gr: gr.scrollTop,
    active: [...document.querySelectorAll(':active')].map(e => e.id || e.tagName).join(',') || '-', hover: [...document.querySelectorAll('.cells>i:hover')].map(e => e.id).join(',')}));
  const send = (type, key, code, vk, text) => cdp.send('Input.dispatchKeyEvent', {type, key, code, windowsVirtualKeyCode: vk, text});
  await p.waitForTimeout(400);
  console.log('start', JSON.stringify(await st()));
  for (let k = 0; k < 3; k++) {
    await send('keyDown', 'Enter', 'Enter', 13, '\r'); await p.waitForTimeout(20); const mid = await st();
    await send('keyUp', 'Enter', 'Enter', 13); await p.waitForTimeout(150);
    console.log('Enter     during', mid.active, ' after', JSON.stringify(await st()));
  }
  await send('keyDown', ' ', 'Space', 32, ' '); await p.waitForTimeout(150); const sp = await st();
  await send('keyUp', ' ', 'Space', 32); await p.waitForTimeout(150);
  console.log('Space     during', JSON.stringify(sp), ' after', JSON.stringify(await st()));
  await p.mouse.move(150, 200); await p.mouse.down(); await p.waitForTimeout(100); await p.mouse.up(); await p.waitForTimeout(150);
  console.log('click     after', JSON.stringify(await st()));
  for (const dy of [100, 100, -100, 30, 30, 30]) { await p.mouse.wheel(0, dy); await p.waitForTimeout(400); console.log(`wheel ${dy}`.padEnd(10), JSON.stringify(await st())); }
  await p.mouse.move(700, 300); await p.waitForTimeout(100); console.log('moved     ', JSON.stringify(await st()));
  for (const k of [['ArrowDown', 40], ['ArrowRight', 39]]) { await send('rawKeyDown', k[0], k[0], k[1]); await send('keyUp', k[0], k[0], k[1]); await p.waitForTimeout(300); console.log(k[0].padEnd(10), JSON.stringify(await st())); }
  await b.close();
})();
