// one_page.js <build dir> — one address for both browsers (gen_css.py ONE; harness only): serves the directory, opens js_in_css.xhtml in Chrome
// and in Firefox, and checks that each requests its own page's sheets and nothing of the other's, that what shows fills the window (Firefox's
// frame) or doesn't exist for it (Chrome's), and that the first program runs to Node's output. Prints `PASS case` / `FAIL case: …`, then
// `PASS n/n` (../../shared/js/verdict.js).
const path = require('path'), fs = require('fs'), http = require('http');
const V = require(path.join(__dirname, '..', '..', 'shared', 'js', 'verdict.js'))();
const { launchFF, launchChrome, pageIn } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
const { consoleCodes, gridText } = require(path.join(__dirname, '..', 'tools', 'page.js'));
(async () => {
  const dir = path.resolve(process.argv[2]), want = fs.readFileSync(path.join(dir, 'ui_exp', 'fizzbuzz.grid'), 'utf8').replace(/\s+$/, '');
  const sheets = d => fs.readdirSync(path.join(dir, d)).filter(f => f.endsWith('.css')).map(f => `/${d}/${f}`).sort();
  let seen = [];
  const srv = http.createServer((q, r) => {
    const u = decodeURI(q.url.split('?')[0]), f = path.join(dir, u); seen.push(u);
    if (!f.startsWith(dir + path.sep) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.statusCode = 404; return r.end(); }
    r.writeHead(200, { 'Content-Type': f.endsWith('.css') ? 'text/css' : 'application/xhtml+xml', 'Cache-Control': 'no-store' }); r.end(fs.readFileSync(f)); });
  await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
  for (const [name, launch, mine] of [['Chrome', launchChrome, 'js_in_css'], ['Firefox', launchFF, 'ff/js_in_css']]) {
    seen = []; const b = await launch(); const p0 = await b.newPage({ viewport: { width: 1300, height: 950 } });
    await p0.goto(`http://127.0.0.1:${srv.address().port}/js_in_css.xhtml`, { timeout: 600000 }); const p = await pageIn(p0); await p.waitForTimeout(3000);
    // (Firefox's frame asks again for what the outer page preloaded: on the site a 304)
    const css = seen.filter(u => u.endsWith('.css')).sort(), once = name === 'Chrome', got = once ? css : [...new Set(css)], exp = sheets(mine), docs = seen.filter(u => u.endsWith('.xhtml'));
    V.ok(`${name}: its ${exp.length} sheets, ${once ? 'once each, ' : ''}and no others`, String(got) === String(exp), `requested ${got.join(' ')}`);
    V.ok(`${name}: its documents`, String(docs) === (name === 'Chrome' ? '/js_in_css.xhtml' : '/js_in_css.xhtml,/ff/js_in_css.xhtml'), docs.join(' '));
    const box = await p0.evaluate(() => { const r = document.querySelector('#ff').getBoundingClientRect();
      return [r.left, r.top, r.width - document.documentElement.clientWidth, r.height - innerHeight, innerHeight - document.documentElement.scrollHeight >= 0 ? 0 : 1].join(); });
    V.ok(`${name}: the frame ${name === 'Chrome' ? 'has no box' : 'fills the window'}`, name === 'Chrome' ? box.startsWith('0,0,-') : box === '0,0,0,0,0', box);
    await p.click('.runbtn'); const t = Date.now(); let halted = false;
    while (!halted && Date.now() - t < 120000) { await p.waitForTimeout(100); halted = await p.evaluate(() => +getComputedStyle(document.querySelector('#cpu')).getPropertyValue('--isHALT') === 1); }
    const out = gridText(await consoleCodes(p)); V.ok(`${name}: the first program's output`, halted && out === want, `${Date.now() - t} ms, ${JSON.stringify(out.slice(0, 60))}`);
    await b.close();
  }
  srv.close();
})().then(V.done, V.crash);
