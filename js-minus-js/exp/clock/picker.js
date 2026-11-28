// picker.js — exp/clock/picker.html in headless Chrome: open the picker, press Enter, compare what CSS read with
// input.value (the harness may read it; the page can't). VALUE=2000-01-02T09:08:07 fills that value instead of using
// the picker (tests the readback; Playwright sets it from script).
//   node exp/clock/picker.js
const path = require('path');
const B = require('../../../shared/js/browser.js').profile('fontcpu');

(async () => {
  const b = await B.launch();
  const p = await B.open(b, path.join(__dirname, 'picker.html'), { viewport: { width: 900, height: 600 } });
  await p.waitForTimeout(500);
  await p.focus('#now');
  if (process.env.VALUE) {
    await p.fill('#now', process.env.VALUE);
  } else {
    await p.keyboard.press('Alt+ArrowDown');           // opens the picker
    await p.waitForTimeout(800);
    await p.keyboard.press('Enter');
  }
  await p.waitForTimeout(1500);
  const r = await p.evaluate(() => {
    const c = document.querySelector('.clock'), cs = getComputedStyle(c);
    const v = n => cs.getPropertyValue(n).trim();
    const rd = document.querySelector('.rd').getBoundingClientRect(); const rds = [rd.width, rd.height];
    return { value: document.querySelector('#now').value, valid: document.querySelector('#now').matches(':valid'),
      css: ['--Y', '--Mo', '--D', '--H', '--Mi', '--S', '--AP', '--h', '--el', '--t'].map(n => n + '=' + v(n)).join(' '),
      rds: rds.join(' '), local: new Date().toString() };
  });
  console.log(JSON.stringify(r, null, 1));
  await p.screenshot({ path: path.join(process.env.OUT || '/tmp', 'picker.png') });
  await b.close();
})();
