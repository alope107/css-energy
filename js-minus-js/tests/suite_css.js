// suite_css.js page.xhtml [name...] — level 3 driver (harness script): for each test, Run off, write the program's
// codes into the latch cells, Run on, wait for the chain's done anchor, read every code/data overlay, compare.
// SHARDS=N runs the tests in N browsers at once (make l3 does), each taking the next test as it finishes one; the lines
// print in the suite's order. The verdicts don't depend on it; the ms column does (the default, 1, for timing).
// Prints `PASS name: ms, err, words` or `FAIL name: … differences` per test, then `PASS n/n` or `FAIL k of n: names`
// (../../shared/js/verdict.js); exit 1 on a failure, 2 if the harness crashed.
const { packCells } = require(require('path').join(__dirname, '..', 'tools', 'page.js'));
const { launch, fileUrl, FF } = require(require('path').join(__dirname, '..', 'tools', 'browser.js'));
const V = require(require('path').join(__dirname, '..', '..', 'shared', 'js', 'verdict.js'))();
const fs = require('fs'), path = require('path');
(async () => {
  const page = path.resolve(process.argv[2]); const exp = JSON.parse(fs.readFileSync(page + '.exp.json', 'utf8'));
  const base = exp._base || 4096; delete exp._base;
  const only = process.argv.slice(3); const names = Object.keys(exp).filter(n => !only.length || only.includes(n));
  const shards = Math.max(1, Math.min(+(process.env.SHARDS || 1), names.length));
  const put = V.inOrder(); let next = 0;
  async function shard() {
    const b = await launch({ args: ['--no-sandbox', '--disable-gpu'] });
    const p = await b.newPage(); const t0 = Date.now();
    await p.goto(fileUrl(page), { timeout: 900000 }); console.log('load', Date.now() - t0, 'ms');
    for (let i; (i = next++) < names.length;) put(i, names[i], ...await test(p, names[i]));
    await b.close();
  }
  async function test(p, name) {
    const e = exp[name];
    const r = await p.evaluate(async ([lines, base, off]) => {
      const frame = () => new Promise(r => requestAnimationFrame(r));
      const run = document.getElementById('run'); run.checked = false; for (let i = 0; i < off; i++) await frame();
      const rows = document.querySelectorAll('.rows > .row');
      rows.forEach((row, k) => { const ln = lines[k] || []; row.querySelectorAll(':scope > i').forEach((c, m) => c.style.setProperty('--lv', ln[m] || 0)); });
      await frame(); await frame();
      const t = performance.now(); run.checked = true;
      const vis = el => el.getClientRects().length > 0;
      let info = 0, ok = 0, d;
      while (performance.now() - t < 240000) {     // (a compile takes ~0.5 s, 15 s at load 100: only a chain that never ends gets here)
        await frame();
        d = [...document.querySelectorAll('.fin')].find(vis);
        info = d ? d.querySelector('.di').getBoundingClientRect().width : 0;
        if (info % 2 === 1) { ok = d.querySelector('.dn').getBoundingClientRect().width; break; }
      }
      const ms = performance.now() - t; const code = {}, data = {};
      // the overlays that can show: the string bytes' (.ovs, in the character chain, before #tcr), those of the live
      // token levels (the visible .fin's level and the levels around it; deeper levels are display: none) and the fin's
      // own, in tree order (with colliding anchor names the last wins). Without a visible .fin, every overlay.
      const sel = '.ov, .ovd, .ovs, .ovn, .ovk, .ovt, .fin > [class^="sd"]'; let els = [];
      if (d && info % 2 === 1) {
        const lv = []; for (let x = d.parentElement; x && x.id !== 'tcr'; x = x.parentElement) lv.push(x);
        els.push(...document.querySelectorAll('.ovs'));
        for (const x of lv.reverse()) els.push(...x.children);
        els.push(...d.children);
      } else els = document.querySelectorAll(sel);
      for (const el of els) {
        if (!el.matches(sel) || !el.getClientRects().length) continue; const an = getComputedStyle(el).anchorName;
        if (an && an !== 'none') (el.classList.contains('ov') ? code : data)[+an.slice(3) + base] = Math.round(el.getBoundingClientRect().width) - 1048576;
      }
      return { ms, info, ok, code, data };
    }, [e.lines.map(packCells), base, FF ? 4 : 1]);      // (Firefox's chain hides a pass after Run goes off: ccpage5.FF_HIDE)
    const err = Math.floor(r.info / 2) % 512;
    const diff = [];
    for (const [kind, want, got] of [['code', e.code, r.code], ['data', e.data, r.data]])
      for (const a of new Set([...Object.keys(want), ...Object.keys(got)])) if (want[a] !== got[a]) diff.push(`${kind}[${a}] want ${want[a]} got ${got[a]}`);
    // a program the compiler must reject: any error code (a token no variant accepts reports 99, not the specific code)
    const good = r.info % 2 === 1 && (e.err ? err !== 0 : err === 0 && diff.length === 0);
    return [good, `${Math.round(r.ms)} ms  err ${err}${e.err ? ' (want ' + e.err + ')' : ''}  words ${Math.floor(r.info / 1024)}` +
      (r.info % 2 === 1 ? '' : '  no done anchor') + (good ? '' : '  ' + diff.slice(0, 4).join('; '))];
  }
  await Promise.all(Array.from({ length: shards }, shard));
})().then(V.done, V.crash);
