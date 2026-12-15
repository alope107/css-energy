// read_values.js page.html want.json: print the computed values of custom properties, as JSON.
// want.json: {elementId: [propertyName, ...]}; output: {elementId: {propertyName: serialized value}}.
// Run by check.py; the page has no script of its own.
const fs = require('fs');
const B = require('../../../js/browser.js').profile('physics');

(async () => {
  const [page, spec] = process.argv.slice(2);
  const want = JSON.parse(fs.readFileSync(spec, 'utf8'));
  const browser = await B.launch();
  try {
    const p = await B.open(browser, page);
    const got = await p.evaluate(want => {
      const out = {};
      for (const [id, names] of Object.entries(want)) {
        const style = getComputedStyle(document.getElementById(id));
        out[id] = Object.fromEntries(names.map(n => [n, style.getPropertyValue('--' + n).trim()]));
      }
      return out;
    }, want);
    process.stdout.write(JSON.stringify(got));
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exit(1); });
