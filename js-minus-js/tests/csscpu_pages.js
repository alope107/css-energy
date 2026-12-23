// csscpu_pages.js dir [name...] — level C2 driver (harness script): each CSS CPU page that tests/csscpu_pages.py built
// in dir runs from load until --halt is 1 (polled every 50 ms, or a twentieth of the time so far, up to 1 s: a poll
// restyles the page between frames, and at 50 ms that slowed a long run by ~5%; MAXMS, default 4 min, at most: a
// limit for a page that never halts, not one a busy machine reaches); its
// console must be Node's output and its step count cc_ref's. SHARDS=N runs N browsers at once, each taking the next page as it finishes one, the most steps
// first (so the longest pages don't start last); the lines print in list order. The verdicts don't depend on it; the ms
// column does (the default, 1, for timing). Prints `PASS name: ms, steps` or `FAIL name: …` per page, then `PASS n/n` or
// `FAIL k of n: names` (../../shared/js/verdict.js); exit 1 on a failure, 2 if the harness crashed. REPEAT=N runs each page N times, for a
// failure seen once in hundreds of runs (HISTORY's early HALT); a failure prints the machine's registers.
const path = require('path'), fs = require('fs');
const V = require(path.join(__dirname, '..', '..', 'shared', 'js', 'verdict.js'))();
const { launch, fileUrl } = require(path.join(__dirname, '..', 'tools', 'browser.js'));
const { consoleCodes, gridText } = require(path.join(__dirname, '..', 'tools', 'page.js'));
(async () => {
  const dir = path.resolve(process.argv[2]); const only = process.argv.slice(3);
  const names = fs.readFileSync(path.join(dir, 'list.txt'), 'utf8').split('\n').filter(n => n && (!only.length || only.includes(n)));
  const shards = Math.max(1, Math.min(+(process.env.SHARDS || 1), names.length));
  const rep = Math.max(1, +(process.env.REPEAT || 1)), label = Array.from({ length: rep }, (_, i) => names.map(n => rep > 1 ? `${n} #${i + 1}` : n)).flat();
  names.push(...Array(rep - 1).fill([...names]).flat());
  const steps = names.map(n => JSON.parse(fs.readFileSync(path.join(dir, n + '.json'), 'utf8')).steps);
  const order = names.map((_, i) => i).sort((a, b) => rep === 1 && steps[b] - steps[a] || a - b);     // (repeated: round after round)
  const put = V.inOrder(); let next = 0;
  // the console as the page shows it: Node's output laid out on the grid (8 columns, 16 rows, wrapping, newlines)
  const grid = (text, cols, rows) => { const cells = new Array(cols * rows).fill(32); let p = 0;
    for (const ch of text) { if (ch === '\n') p = (Math.floor(p / cols) + 1) * cols % (cols * rows); else { cells[p] = ch.charCodeAt(0); p = (p + 1) % (cols * rows); } }
    return gridText(cells, rows, cols); };
  async function shard() {
    const b = await launch({});
    for (let k; (k = next++) < names.length;) {
      const i = order[k], name = names[i], im = JSON.parse(fs.readFileSync(path.join(dir, name + '.json'), 'utf8'));
      const p = await b.newPage({ viewport: { width: 1200, height: 800 } }); const t0 = Date.now();
      await p.goto(fileUrl(path.join(dir, name + '.html')), { timeout: 120000 });
      let r = { halted: false, steps: 0 };
      while (Date.now() - t0 < +(process.env.MAXMS || 240000) && !r.halted) {
        await p.waitForTimeout(Math.min(1000, Math.max(50, (Date.now() - t0) / 20)));
        r = await p.evaluate(() => { const cs = getComputedStyle(document.querySelector('#cpu')); return { halted: +cs.getPropertyValue('--halt') === 1, steps: +cs.getPropertyValue('--steps') }; });
      }
      const ms = Date.now() - t0;
      const got = gridText(await consoleCodes(p), im.rows, im.cols), want = grid(im.expected, im.cols, im.rows);
      const good = r.halted && got === want && r.steps === im.steps;
      const regs = good ? '' : '  ' + await p.evaluate(() => { const cs = getComputedStyle(document.querySelector('#cpu')); return 'pc fp rpc rfp pend pic pst optr rLm stale pstale k par init go'.split(' ').map(n => n + ' ' + cs.getPropertyValue('--' + n)).join(', '); });
      await p.close();
      put(i, label[i], good, `${String(ms).padStart(6)} ms  steps ${r.steps}${r.steps === im.steps ? '' : ' (want ' + im.steps + ')'}` +
        (r.halted ? '' : '  no HALT') + (got === want ? '' : `  console ${JSON.stringify(got.slice(0, 40))} want ${JSON.stringify(want.slice(0, 40))}`) + regs);
    }
    await b.close();
  }
  await Promise.all(Array.from({ length: shards }, shard));
})().then(V.done, V.crash);
