// fpu32_page.js cases.json — fpu32_check.py --page's browser half (harness script): one rule per instruction with its
// declarations, one element per case with the operands inline; prints every declaration's computed value, {instruction: [{name: value}]}.
const path = require('path'), fs = require('fs');
const { launch } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
(async () => {
  const page = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), out = {}, b = await launch({});
  for (const op in page) {      // (a page each: the instructions' temporaries share names)
    const { css, cases } = page[op], outs = css.map(d => d[0]).filter(n => !n.startsWith('fq')), names = [...new Set([...css.map(d => d[0]), ...cases.flatMap(Object.keys)])];
    const p = await b.newPage();
    await p.setContent('<!doctype html><style>' + names.map(n => `@property --${n}{syntax:"<integer>";inherits:false;initial-value:0}`).join('') +
      'i{' + css.map(([n, v]) => `--${n}:${v};`).join('') + '}</style><body>');
    out[op] = await p.evaluate(([cases, outs]) => {
      const d = document.createElement('div'); d.innerHTML = cases.map(c => `<i style="${Object.entries(c).map(([k, v]) => `--${k}:${v}`).join(';')}"></i>`).join('');
      document.body.append(d);
      return [...d.children].map(e => { const c = getComputedStyle(e); return Object.fromEntries(outs.map(n => [n, +c.getPropertyValue('--' + n)])); });
    }, [cases, outs]);
    await p.close();
  }
  await b.close(); process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(2); });
