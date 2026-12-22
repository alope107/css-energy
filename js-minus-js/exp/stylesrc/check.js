// node exp/stylesrc/check.js [build/stylesrc.xhtml]: the stylesheet editor typed like a user; what CSS decodes vs what it shows.
const { launch, fileUrl } = require('../../tools/browser.js');
const page = process.argv[2] || 'build/stylesrc.xhtml';
const res = [];
const verdict = (name, ok, detail) => { res.push([name, ok]); console.log(`${ok ? 'PASS' : 'FAIL'} ${name}: ${detail}`); };
(async () => {
  const b = await launch(); const p = await b.newPage(); p.setDefaultTimeout(10000);
  await p.goto(fileUrl(page)); await p.evaluate(() => document.fonts.ready);
  // per row: the text after the hidden start (from the DOM), what the 64 decoders print, the row's status
  const read = () => p.evaluate(() => [...document.querySelectorAll('#rb .row')].map((r, k) => {
    const st = document.querySelector(`#ed style:nth-of-type(1)`) && [...document.querySelectorAll('#ed style')].find(s => s.textContent.startsWith(`#r${String(k).padStart(2, '0')}{`));
    const want = st ? st.textContent.replace(/^#r\d\d\{--l:'/, '') : null;
    const got = [...r.querySelectorAll('u')].map(u => { const c = getComputedStyle(u, '::before').content; return c === 'none' ? '' : JSON.parse(c); }).join('').replace(/·/g, ' ');
    return { want, got, st: getComputedStyle(r.querySelector('.st'), '::before').content };
  }));
  const same = rows => rows.filter(r => r.want !== null && r.st === '""' && r.got === r.want.slice(0, 64)).length;
  let rows = await read();
  verdict('initial', same(rows) === 24, `${same(rows)}/24 rows decoded = their text (e.g. ${JSON.stringify(rows[2].got)})`);

  const line = k => p.locator('#ed .ln').nth(k);
  let bb = await line(3).boundingBox();
  await p.mouse.click(bb.x + bb.width - 4, bb.y + 11); await p.keyboard.press('End'); await p.keyboard.type(' // hi "x"');
  rows = await read();
  verdict('type at a line end', rows[3].got === rows[3].want && rows[3].got.endsWith('// hi "x"'), JSON.stringify(rows[3].got));

  bb = await line(5).boundingBox();
  await p.mouse.click(bb.x + 2, bb.y + 11);
  const caret = await p.evaluate(() => getSelection().anchorOffset);
  await p.keyboard.type('Z');
  rows = await read();
  verdict('click at a line start, type', caret === 10 && rows[5].got.startsWith('Z'), `caret after the hidden start (offset ${caret}); row 5 ${JSON.stringify(rows[5].got)}`);

  await p.keyboard.press('Home'); await p.keyboard.type('Q');
  rows = await read();
  verdict('Home, type (the known trap)', rows[5].st !== '""', `row 5 status ${rows[5].st}: the start is broken, as expected`);
  await p.keyboard.press('Backspace');
  rows = await read();
  verdict('Backspace mends it', rows[5].st === '""' && rows[5].got === rows[5].want, JSON.stringify(rows[5].got));

  bb = await line(4).boundingBox();
  await p.mouse.click(bb.x + 2, bb.y + 11); await p.keyboard.press('Backspace');
  rows = await read();
  const broke = rows[4].st;
  await p.keyboard.press('Control+z'); rows = await read();
  verdict('Backspace in the first column (the trap), Ctrl+Z', broke !== '""' && rows[4].st === '""' && rows[4].got === rows[4].want, `row 4 ${broke} after Backspace, then ${JSON.stringify(rows[4].got)}`);

  await p.mouse.click(bb.x + 2, bb.y + 11); await p.keyboard.press('Home');
  const t = Date.now();
  const r = await Promise.race([p.keyboard.press('Backspace').then(() => 'done'), new Promise(r => setTimeout(() => r('hung'), 5000))]);
  const joined = r === 'done' && await p.evaluate(() => [...document.querySelectorAll('#ed .ln')].filter(l => getComputedStyle(l).backgroundColor === 'rgb(255, 238, 221)').length);
  verdict('Home, Backspace: lines joined (marked)', r === 'done' && joined === 1, `${r} in ${Date.now() - t} ms; ${joined} line marked joined`);
  if (r !== 'done') { console.log(`FAIL ${res.filter(x => !x[1]).length} of ${res.length}`); process.exit(1); }
  rows = await read();
  const j4 = rows[4].st;
  await p.keyboard.press('Control+z'); rows = await read();
  verdict('joined: row 4 unread, Ctrl+Z restores', j4 === '"unread"' && rows[4].got === rows[4].want && rows[4].st === '""', `row 4 ${j4}, then ${JSON.stringify(rows[4].got)}`);

  await p.keyboard.press('End'); await p.keyboard.press('Enter'); await p.keyboard.type('let y = 2;');
  const enter = await p.evaluate(() => [...document.querySelectorAll('#ed .ln')].filter(l => getComputedStyle(l).backgroundColor === 'rgb(255, 221, 221)').map(l => l.textContent));
  verdict('Enter makes an unread line (marked)', enter.length === 1 && enter[0] === 'let y = 2;', JSON.stringify(enter));

  // cost: one line's stylesheet changed, style + layout of the page (in-page, forced)
  const ms = await p.evaluate(() => { const s = [...document.querySelectorAll('#ed style')][2].firstChild, ts = [];
    for (let i = 0; i < 40; i++) { const t = performance.now(); s.appendData('x'); document.body.offsetHeight; ts.push(performance.now() - t); s.deleteData(s.length - 1, 1); document.body.offsetHeight; }
    ts.sort((a, b) => a - b); return ts[20].toFixed(1); });
  const all = await p.evaluate(() => { const ss = [...document.querySelectorAll('#ed style')].map(s => s.firstChild); const t = performance.now();
    ss.forEach(s => s.appendData('x')); document.body.offsetHeight; return (performance.now() - t).toFixed(1); });
  console.log(`cost: one line edited ${ms} ms (median of 40), every line at once ${all} ms (style + layout, forced)`);
  const bad = res.filter(x => !x[1]);
  console.log(bad.length ? `FAIL ${bad.length} of ${res.length}: ${bad.map(x => x[0]).join(', ')}` : `PASS ${res.length}/${res.length}`);
  await b.close(); process.exit(bad.length ? 1 : 0);
})();
