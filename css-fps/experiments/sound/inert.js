// inert.js url: a label for a hidden submit button: does `interactivity: inert` on the button (#ib) or the form (#if)
// stop the click's submission? And does the focus stay on #app?
const B = require('../../../shared/js/browser.js').profile('physics');
(async () => {
  const b = await B.launch(); const p = await b.newPage(); await p.goto(process.argv[2]);
  let navs = 0; p.on('framenavigated', f => /snd\.html/.test(f.url()) && navs++);
  console.log('supports interactivity:', await p.evaluate(() => CSS.supports('interactivity', 'inert')));
  for (const [name, cb] of [['plain', null], ['button inert', 'ib'], ['form inert', 'if'], ['plain again', null]]) {
    await p.evaluate(() => { ib.checked = false; if_ = document.getElementById('if'); if_.checked = false; });
    if (cb) await p.evaluate(cb => document.getElementById(cb).checked = true, cb);
    navs = 0; await p.mouse.click(150, 50); await p.waitForTimeout(400);
    console.log(`${name}: submissions ${navs}; focus ${await p.evaluate(() => document.activeElement.id)}; history ${await p.evaluate(() => history.length)}`);
  }
  await b.close();
})();
