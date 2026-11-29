// link.js url: a click on a link (HTML <a>, SVG <a>) inside the focused <button id=app>: where focus goes, whether
// #app's popover toggles, whether the named iframe navigates; then Enter and Space on #app
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const p = await b.newPage();
  await p.goto(process.argv[2]);
  let navs = 0; p.on('framenavigated', f => f !== p.mainFrame() && f.url().includes('snd') && navs++);
  const st = () => p.evaluate(() => `focus=${document.activeElement.id || document.activeElement.tagName} popover=${document.getElementById('jp').matches(':popover-open')}`);
  for (const [name, x] of [['html a', 50], ['svg a', 200], ['no link', 350]]) {
    await p.mouse.move(x, 50); navs = 0;
    const hov = await p.evaluate(() => [...document.querySelectorAll('.cell:hover')].map(e => e.id).join());
    await p.mouse.down(); const mid = await st(); await p.mouse.up(); await p.waitForTimeout(300);
    console.log(`${name}: hover ${hov}; after mousedown ${mid}; after click ${await st()}; iframe navigations ${navs}`);
    navs = 0; await p.keyboard.press('Enter'); await p.waitForTimeout(200);
    console.log(`   Enter: ${await st()}; navigations ${navs}`);
    await p.evaluate(() => document.getElementById('app').focus());
  }
  await b.close();
})();
