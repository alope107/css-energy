// startup.js rounds page.xhtml [page.xhtml ...] — how long a program takes to start and run as a visitor sees it (harness only).
// Pages in turn in one browser, the order reversed every round; each value is also given as a ratio to the first page's of the
// same round. Nothing here asks the page for a frame or a layout while it is timed: a requestAnimationFrame loop or a polled
// getComputedStyle hides what a compile cut into frames costs (BENCHMARKS §32). ResizeObservers, which run in a frame when its
// layout is done, note when the program is compiled and the machine's step count (the place of its register's box).
//   same: press Run on the same program again.  switch: run FizzBuzz, Edit it running, pick the program, Run 150 ms later.
//   ms from Run's release: compiled; N: N steps. PK: the program (2, primes); STEPS: 60,300; MODE: same,switch; HOLD: ms to wait for them at most (15000)
const path = require('path'), { launch, fileUrl } = require(path.join(__dirname, 'browser.js'));
const { quantile } = require(path.join(__dirname, '..', '..', 'shared', 'js', 'trace.js'));
const env = (k, d) => process.env[k] || d, PK = env('PK', '2'), STEPS = env('STEPS', '60,300').split(',').map(Number), HOLD = +env('HOLD', 15000);
(async () => {
  const [rounds, ...files] = process.argv.slice(2), b = await launch(), P = [];
  const checked = p => p.evaluate(() => document.querySelector('#run').checked);
  let at; const press = async p => { await p.mouse.move(...at); await p.mouse.down(); await p.waitForTimeout(80); await p.mouse.up(); };
  const edit = async p => { while (await checked(p)) { await press(p); await p.waitForTimeout(150); } await p.waitForTimeout(400); };
  const pick = (p, k) => p.click(`label[for=pk${k}]`);
  for (const f of files) {
    const p = await b.newPage({ viewport: { width: 1300, height: 950 } }); await p.goto(fileUrl(f), { timeout: 600000 }); await p.waitForTimeout(5000);
    const q = await p.locator('.runbtn').boundingBox(); at = [q.x + q.width / 2, q.y + q.height / 2];
    await pick(p, 1); await press(p); await p.waitForTimeout(4000);     // (the CPU's boxes exist only while Run is on)
    await p.evaluate(last => {
      const run = document.querySelector('#run'), cst = document.querySelector('.cst'), cpu = [...document.querySelectorAll('#clk *')];
      const reg = cpu.find(e => getComputedStyle(e).viewTimelineName.split(/[ ,]+/).includes('--steps')); let t0 = 0; window.log = {};
      run.addEventListener('change', () => { t0 = run.checked ? performance.now() : 0; if (t0) { window.log = { steps: [] }; log.end = new Promise(r => log.stop = r); } });
      new ResizeObserver(() => { if (t0 && !log.compiled && cst.getBoundingClientRect().width > 1) log.compiled = performance.now() - t0; }).observe(cst);
      const ro = new ResizeObserver(() => { if (t0 && log.compiled) { log.steps.push([performance.now() - t0, reg.offsetTop]); if (reg.offsetTop >= last) log.stop(); } }); cpu.forEach(e => ro.observe(e));
    }, Math.max(...STEPS));
    await edit(p); P.push(p);
  }
  for (const mode of env('MODE', 'same,switch').split(',')) {
    const R = files.map(() => []);
    for (let r = -1; r < +rounds; r++) for (let j = 0; j < files.length; j++) {
      const i = r % 2 ? j : files.length - 1 - j, p = P[i]; await p.bringToFront();
      if (mode === 'switch') { await pick(p, 1); await p.waitForTimeout(200); await press(p); await p.waitForTimeout(2000); await edit(p); }
      await pick(p, PK); await p.waitForTimeout(mode === 'switch' ? 150 : 600); await press(p);
      const o = await p.evaluate(ms => Promise.race([log.end, new Promise(r => setTimeout(r, ms))]).then(() => ({ compiled: log.compiled, steps: log.steps })), HOLD); await edit(p);
      if (r >= 0) R[i].push([o.compiled, ...STEPS.map(n => (o.steps.find(x => x[1] >= n) || [NaN])[0])]);
    }
    R.forEach((a, i) => console.log(`${mode} ${i}`, ['compiled', ...STEPS].map((n, k) => { const x = a.map((o, r) => o[k] / R[0][r][k]).filter(isFinite), v = a.map(o => o[k]).filter(isFinite);
      return v.length ? `${n} ${quantile(v, .5).toFixed(0)} ms x${quantile(x, .5).toFixed(2)} (${quantile(x, .25).toFixed(2)}-${quantile(x, .75).toFixed(2)}${v.length < a.length ? `, ${a.length - v.length} never` : ''})` : `${n} never`; }).join(' | ')));
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(2); });
