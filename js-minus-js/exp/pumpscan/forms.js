// forms.js: what a textarea's text looks like after a form GET into a data: iframe, per enctype (Blink: text/plain is ignored on GET).
// Probe 1: what a textarea's text looks like after a form GET into a data: iframe, per enctype.
const { launch } = require('./common.js');
const TXT = 'a b+c%41%zz"q\'<x>&amp;\n#h\ti%15';
(async () => {
  const b = await launch();
  const p = await b.newPage();
  for (const enc of ['application/x-www-form-urlencoded', 'text/plain']) {
    await p.setContent(`<form action="data:text/plain;charset=utf-8,P" method="get" enctype="${enc}" target="o">
      <textarea name="c"></textarea><input type="hidden" name="z" value="%00%22tail"><button id="g">g</button></form><iframe name="o"></iframe>`);
    await p.fill('textarea', TXT);
    await p.click('#g'); await p.waitForTimeout(500);
    const f = p.frame({ name: 'o' });
    const body = await f.evaluate(() => document.body.innerText);
    console.log(enc, '\n  url :', JSON.stringify(f.url()), '\n  body:', JSON.stringify(body));
  }
  await b.close();
})();
