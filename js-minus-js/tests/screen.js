// screen.js page.xhtml [case …] — the page as screens show it (harness only): zoomed, in a short window, clicked by a hand. The other levels run at
// scale 1 in a window that holds the page, and Playwright's click() waits until nothing covers the button: they passed while no program
// compiled at a zoom of 90% or 110%, or in a window under 300 px tall, and while Edit took one press in ten (until 2026-12-24).
// Prints `PASS case: {json}` or `FAIL case: {json}` (or `KNOWN case: …`, neither), then `PASS n/n` or `FAIL k of n: cases` (../../shared/js/verdict.js). SHARDS=N: N at once.
const path = require('path'), { launch, pageIn, fileUrl } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
const { typeLines, latchRows, consoleCodes, gridText, settled } = require(path.join(__dirname, '..', 'tools', 'page.js'));
const FF = process.env.BROWSER === 'firefox';
const V = require(path.join(__dirname, '..', '..', 'shared', 'js', 'verdict.js'))();
const until = (p, f) => p.waitForFunction(f, null, { polling: 50, timeout: 60000 });
const on = p => p.evaluate(() => document.querySelector('#run').checked);

// 24 rows, most as wide as the editor reads and of the characters with the largest codes: the widths the scan must read to 5e-7
const WIDE = [...Array.from({ length: 21 }, (_, i) => '//' + '~}|{zyx'.repeat(9).slice(0, 62 - i % 3)), 'var a = "HEFILT", b = "~ag";', 'console.log(a + 17);', 'console.log(b);'], OUT = 'HEFILT17\n~ag';
async function runs(p) {
  await typeLines(p, WIDE); await settled(p, 300); await p.evaluate(() => document.activeElement.blur()); await p.evaluate(() => document.querySelector('#run').click());
  await until(p, () => getComputedStyle(document.querySelector('#cpu')).getPropertyValue('--isHALT') === '1' || /error/.test(getComputedStyle(document.querySelector('.cstv'), '::before').content))
    .catch(() => {});     // (a misread program can run for ever: the rows say it was misread)
  const rows = await latchRows(p), out = gridText(await consoleCodes(p));
  return { misread: WIDE.filter((l, i) => rows[i] !== l).length, out };
}
const right = o => !o.misread && o.out === OUT;
// how far from its line the worst letter is, in px: a cell's strip of characters is moved by 240 px a code (gen_css.py's Console)
const offLine = p => p.evaluate(() => Math.max(...[...document.querySelectorAll('.oc .cg')].map(e => { const m = parseFloat(getComputedStyle(e, '::after').marginTop) / 240; return 240 * Math.abs(m - Math.round(m)); })));

// (the browser's own scale: what a context's deviceScaleFactor emulates leaves the layout, and the fonts' sizes, at scale 1)
const zoomed = z => ({ scale: z, check: async p => { const o = await runs(p); if (!FF) o.offLine = +(await offLine(p)).toFixed(3); return [right(o) && !(o.offLine > 0.1), o]; } });
const CASES = {
  'zoom 90%': zoomed(0.9), 'zoom 110%': zoomed(1.1), 'zoom 125%': zoomed(1.25),
  // (typing in the last rows scrolls #app, as in a normal window zoomed to 400%. Not Firefox's: it doesn't scroll, uipage.py)
  'a window 240 px tall': { size: { width: 1300, height: 240 }, check: async p => { const o = await runs(p); o.scrolled = await p.evaluate(() => document.querySelector('#app').scrollTop); return [right(o) && (FF || o.scrolled > 0), o]; } },
  // a press as long as a person's: the CPU's boxes are as wide as RAM words, and must not take it
  'one press on Edit stops a program': { check: async p => {
    await typeLines(p, ['var a = [], i = 0, s = "";', 'while (true) {', '  i = i + 1; a[i % 40] = i; s = "x" + i;', '  console.log(s);', '}']); let stopped = 0; const n = 4;
    for (let i = 0; i < n; i++) {
      await settled(p, 300); await p.evaluate(() => document.querySelector('#run').click()); await until(p, () => +getComputedStyle(document.querySelector('#cpu')).getPropertyValue('--steps') > 20);
      const [x, y] = await p.evaluate(() => { const q = document.querySelector('.runbtn').getBoundingClientRect(); return [q.x + q.width / 2, q.y + q.height / 2]; });
      await p.mouse.move(x, y); await p.mouse.down(); await p.waitForTimeout(80); await p.mouse.up(); await settled(p, 300);
      if (await on(p)) await p.evaluate(() => document.querySelector('#run').click()); else stopped++;
    }
    return [stopped === n, { presses: n, stopped }]; } },
};
// Firefox's page is misread at the zoom levels where its scan font's 16px are cut (docs/ENGINE_NOTES.md 125): printed, neither pass nor fail
const KNOWN_FF = ['zoom 90%', 'zoom 110%'];

(async () => {
  const [pg, ...only] = process.argv.slice(2), names = only.length ? only : Object.keys(CASES);
  await V.run(names, async name => {
    const { scale, size = { width: 1300, height: 950 }, check } = CASES[name];
    const b = await launch(!scale ? {} : FF ? { firefoxUserPrefs: { 'layout.css.devPixelsPerPx': String(scale) } } : { extraArgs: [`--force-device-scale-factor=${scale}`, '--window-size=1500,1000'] });
    try {
      const p0 = await b.newPage({ viewport: scale ? null : size }); p0.setDefaultTimeout(60000); await p0.goto(fileUrl(pg), { timeout: 600000 }); const p = await pageIn(p0); await settled(p, 500);
      if (scale) { const z = await p.evaluate(() => devicePixelRatio); if (Math.abs(z - scale) > 0.01) throw new Error(`the page is at scale ${z}`); }
      const r = await check(p); if (FF && KNOWN_FF.includes(name)) V.log(`KNOWN ${name}: ${r[0]} ${JSON.stringify(r[1])}`); else V.ok(name, r[0], JSON.stringify(r[1]));
    } catch (e) { V.ok(name, false, e.message.split('\n')[0]); }
    await b.close();
  }, +process.env.SHARDS || 1);
})().then(V.done, V.crash);
