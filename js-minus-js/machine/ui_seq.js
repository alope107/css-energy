// ui_seq.js page.xhtml [prog expected]... — act like a user (harness only): Run the initial program,
// then for each further program: Edit, retype the editor, Run, and check the console (or the status, for 'ERR:text').
// SHARDS=N runs the programs in N browsers at once (make l5 does), each taking the next
// program as it finishes one, the longest source first (compiling is most of a program's time, so the slowest don't
// start last); their lines print in the arguments' order. The first browser runs the initial program; the others type their first program into
// a page that never ran. The verdicts don't depend on N; compiledMs and haltMs do
// (the default, 1, for timing, keeps the arguments' order).
// Between the steps it waits for the page, not for a time: its fonts, then two frames (the edit is laid out). INITWAIT=ms, TYPEWAIT=ms wait
// that long as well, after the load and after typing: when timing, INITWAIT=6000 (Chrome's Translate reads the text at first, ENGINE_NOTES 113).
// NETROOT=dir: serve dir with the network gateway (net/server.js) and open the page there over http, not file: (the NET
// instruction's modem needs both; each page gets its own gateway session). PAGEURL=url: open the page there instead (a page
// some other server serves, as net/nodecss's browser does). RUNMS=ms: how long a program may run (240,000). An expected
// 'STOP:ms' instead of a file: stop the program after ms with Edit, as a user would, and pass if it was still running
// (net/nodecss/test.sh STOPTEST=1: the next program's fetch must not get the stopped one's answer).
// Prints `PASS label: {json}` or `FAIL label: {json}` (what the console got after a failure) per run, then `PASS n/n` or `FAIL k of n: labels` (../../shared/js/verdict.js); exit 1 on a
// failure, 2 if the harness crashed. The JSON (compiledMs, haltMs, steps, status, words, ok) is what ab.js -p reads.
const { launch, pageIn, fileUrl, envArgs } = require(require('path').join(__dirname, '..', 'tools', 'browser.js'));
const { consoleCodes, gridText, typeLines, latchRows, settled } = require(require('path').join(__dirname, '..', 'tools', 'page.js'));
const fs = require('fs'), path = require('path');
const V = require(path.join(__dirname, '..', '..', 'shared', 'js', 'verdict.js'))();
(async () => {
  const [pg, ...rest] = process.argv.slice(2);
  const progs = []; for (let i = 0; i < rest.length; i += 2) progs.push([rest[i], rest[i + 1]]);
  const shards = Math.max(1, Math.min(+(process.env.SHARDS || 1), progs.length));
  const size = progs.map(([f]) => fs.statSync(f).size);
  const order = progs.map((_, i) => i).sort((a, b) => shards > 1 && size[b] - size[a] || a - b);
  const put = V.inOrder(); let next = 0;
  const NR = process.env.NETROOT;
  const srv = NR && await require(path.join(__dirname, '..', 'net', 'server.js')).serve(path.resolve(NR), 0, {}, { log: process.env.NETLOG ? (...a) => console.log('net', ...a) : undefined });
  const at = process.env.PAGEURL || (NR ? `http://127.0.0.1:${srv.address().port}/${path.relative(NR, pg)}` : fileUrl(pg));
  // (a page another server serves, node.css's, keeps the times it was tested with)
  const ready = (p, ms, extra) => process.env.PAGEURL ? p.waitForTimeout(+(extra || ms)) : settled(p, ms).then(() => extra && p.waitForTimeout(+extra));
  async function session(_, shard) {
    const b = await launch({ extraArgs: envArgs('FLAGS') });
    let p = await b.newPage(process.env.FLAGS ? { viewport: null } : { viewport: { width: 1300, height: 950 } });
    // (a click waits for the page's answer, which comes after the compile's one long frame: seconds, and past Playwright's 30 s on a machine at load 100)
    p.setDefaultTimeout(+(process.env.RUNMS || 240000));
    const t0 = Date.now(); await p.goto(at, { timeout: 600000 }); p = await pageIn(p); console.log('load ms', Date.now() - t0);
    const st = () => p.evaluate(() => { const c = getComputedStyle(document.querySelector('#cpu')); return { steps: +c.getPropertyValue('--steps'), kind: +c.getPropertyValue('--kind'),
      halted: +c.getPropertyValue('--isHALT') === 1, shown: +getComputedStyle(document.querySelector('.status .num')).getPropertyValue('--v'),
      status: getComputedStyle(document.querySelector('.cstv'), '::before').content.replace(/"/g, ''), n: getComputedStyle(document.querySelector('.cstv')).getPropertyValue('--csn') }; });
    const out = async () => gridText(await consoleCodes(p));
    async function run(label, want) {
      const t = Date.now(); await p.click('.runbtn'); let r, comp = null;
      const stopMs = want.startsWith('STOP:') ? +want.slice(5) : 0;
      while (Date.now() - t < (stopMs || +(process.env.RUNMS || 240000))) { await p.waitForTimeout(100); r = await st(); if (comp === null && /compiled|error/.test(r.status)) comp = Date.now() - t; if (r.halted || /error/.test(r.status)) break; }
      const o = await out(); let ok;
      if (stopMs) ok = !r.halted && !/error/.test(r.status); else if (want.startsWith('ERR:')) ok = r.status.includes(want.slice(4)); else ok = o === want.replace(/\s+$/, '') && r.shown === r.steps;     // (the status line's steps are a copy: gen_css.py SHOWN)
      const line = JSON.stringify({ label, compiledMs: comp, haltMs: Date.now() - t, steps: r.steps, ...(r.halted && r.shown !== r.steps ? { shownSteps: r.shown } : {}), status: r.status, words: r.n, ok }), lines = [];
      if (!ok) { lines.push('got:\n' + o); lines.push('editor: ' + JSON.stringify(await p.evaluate(() => document.querySelector('#ed').innerText)) + '\nlatches:\n' + (await latchRows(p)).join('\n')); }
      return [label, ok, line, lines.join('\n')];
    }
    async function type(file) {
      if (await p.evaluate(() => document.querySelector('#run').checked)) await p.click('.runbtn');           // Edit
      await ready(p, 300);
      await typeLines(p, fs.readFileSync(file, 'utf8').replace(/\n$/, '').split('\n'));
      await ready(p, 500, process.env.TYPEWAIT);
    }
    await ready(p, 3000, process.env.INITWAIT);
    if (shard === 0) {
      const [l0, ok0, line0, more0] = await run('initial', process.env.EXP1 ? fs.readFileSync(process.env.EXP1, 'utf8') : 'ERR:compiled');
      V.ok(l0, ok0, line0); if (more0) console.log(more0);
    }
    for (let k; (k = next++) < progs.length;) {
      const i = order[k], [file, exp] = progs[i]; await type(file);
      put(i, ...await run(path.basename(file), /^(ERR|STOP):/.test(exp) ? exp : fs.readFileSync(exp, 'utf8')));
    }
    await b.close();
  }
  await Promise.all(Array.from({ length: shards }, session));
  if (srv) srv.close();
})().then(V.done, V.crash);
