// test.js [page]: the frame recorder end to end, pass/fail (~40 s; headful: run it under `xvfb-run -a`; DBG=1 logs the encoder): its server on a free port writing to a temp dir,
// rec.html in headless Chromium sharing its own tab (--auto-accept-this-tab-capture), a walk, S in the game's frame,
// then the capture's files (frames the game's size, state rows with the player moving, the walk's key in the events),
// the viewer (a frame shown, M marks it, Ctrl+S writes notes.json) and repro.js on a marked frame. Harness only.
const B = require('../../../shared/js/browser.js').profile('physics');
const V = require('../../../shared/js/verdict.js')();
const fs = require('fs'), os = require('os'), path = require('path'), { spawn, execFileSync } = require('child_process');
const page = process.argv[2] || 'css-fps/out/cascade.html';
// (asleep above SK + 0.5: the page's SLEEP_K, from its BODYINFO)
const SK = +(fs.readFileSync(path.join(__dirname, '../../..', page), 'utf8').match(/<!--BODYINFO .*?"SLEEP_K": ?(\d+)/) || [0, 45])[1];
// (tab capture needs a headful browser, so a display: run it under xvfb-run. An Xvfb this script started itself, or
// this script run again under xvfb-run from here, gave a browser that drew 2-4 frames a second, idle, unexplained)
if (!process.env.DISPLAY) { console.log('FAIL harness: needs a display (tab capture is headful): xvfb-run -a node tools/rec/test.js'); process.exit(2); }
(async () => {
  const check = V.ok;
  const cap = fs.mkdtempSync(path.join(os.tmpdir(), 'rec-'));
  const port = 20000 + Math.floor(Math.random() * 20000);
  const srv = spawn('node', [path.join(__dirname, 'server.js'), String(port)], { env: { ...process.env, CAPTURES: cap }, stdio: ['ignore', 'pipe', 'inherit'] });
  await new Promise(ok => srv.stdout.once('data', ok));
  const b = await B.launch({ headless: false, extraArgs: ['--auto-accept-this-tab-capture'] });
  try {
    const p = await b.newPage({ viewport: { width: 1280, height: 760 } });
    p.on('pageerror', e => console.log('page error:', e.message));
    if (process.env.DBG) p.on('console', m => console.log('console:', m.text()));
    await p.goto(`http://127.0.0.1:${port}/css-fps/tools/rec/rec.html?page=${encodeURIComponent(page)}${process.env.DBG ? '&dbg' : ''}`);
    // (the room at rest first, as tools/lib.js ready: capture started while the page still loads can stall it here)
    const atRest = () => p.evaluate(SK => { const d = document.getElementById('game').contentDocument, ls = d && d.readyState === 'complete' && d.getElementById('LS');
      if (!ls) return false; const s = getComputedStyle(ls), g = r => +s.getPropertyValue('--' + r);
      return [1, 2, 3, 4, 5, 6].every(i => g('SC' + i) > SK + 0.5 || !s.getPropertyValue('--SC' + i)) && Math.abs(g('VY0')) < 1; }, SK);
    for (let k = 0; !(await atRest()); k++) { if (k > 150) throw new Error('the room never came to rest'); await p.waitForTimeout(200); }
    await p.waitForTimeout(1000);
    await p.click('#start');
    // (frames come only when the picture changes: none from a room at rest, so walk first)
    await p.waitForFunction(() => /^(keeping|capturing)/.test(document.getElementById('status').textContent), null, { timeout: 15000 });
    await p.waitForTimeout(2000);     // (Chrome's "sharing this tab" bar takes the focus as it appears: click after it)
    const fr = p.frame({ url: /out\// }) || p.frames()[1];
    await fr.click('#app', { timeout: 5000 }).catch(e => console.log('click:', e.message.split('\n').slice(0, 6).join(' / ')));
    await p.waitForTimeout(500);
    if (process.env.DBG) console.log('focus:', await fr.evaluate(() => `${document.activeElement && document.activeElement.id} frame ${document.hasFocus()}`), 'top', await p.evaluate(() => `${document.activeElement.tagName} ${document.hasFocus()} ${document.visibilityState}`));
    await p.keyboard.down('ArrowUp');
    const rate = w => w.evaluate(() => new Promise(ok => { let n = 0; const t0 = performance.now(); const f = () => { n++; if (performance.now() - t0 < 500) requestAnimationFrame(f); else ok(n * 2); }; requestAnimationFrame(f); }));
    if (process.env.DBG) console.log('raf top', await rate(p), 'frame', await rate(fr), 'z', await fr.evaluate(() => getComputedStyle(document.getElementById('LS')).getPropertyValue('--Z0')));
    await p.waitForTimeout(1200);
    const status = await p.textContent('#status');
    await p.keyboard.up('ArrowUp');
    await p.waitForTimeout(300);
    await p.keyboard.press('s');
    await p.waitForFunction(() => /^saved|failed/.test(document.getElementById('status').textContent), null, { timeout: 60000 });
    const saved = await p.textContent('#status');
    check('save', /^saved/.test(saved), saved.trim());
    const name = (saved.match(/captures\/(\S+)/) || [])[1];
    const dir = path.join(cap, name || 'none');
    const meta = fs.existsSync(path.join(dir, 'frames.json')) && JSON.parse(fs.readFileSync(path.join(dir, 'frames.json'), 'utf8'));
    const st = meta && JSON.parse(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'));
    if (meta) {
      const jpg = fs.readFileSync(path.join(dir, meta.frames[0].f));
      // (JPEG SOF0/SOF2 marker: height, width)
      let k = 2, w = 0, h = 0; while (k < jpg.length) { const m = jpg[k + 1], len = jpg.readUInt16BE(k + 2); if (m === 0xc0 || m === 0xc2) { h = jpg.readUInt16BE(k + 5); w = jpg.readUInt16BE(k + 7); break; } k += 2 + len; }
      check('frames', meta.frames.length > 20 && Math.abs(w - meta.view[0]) <= 2 && Math.abs(h - meta.view[1]) <= 2, `${meta.frames.length} frames, ${w}x${h} (the game's frame ${meta.view.join('x')}), ${status.trim()}, cropped ${meta.cropped}, ${fs.readdirSync(dir).filter(f => /^sheet/.test(f)).length} sheets`);
      const z = st.cols.indexOf('Z0'), rows = st.rows.filter(r => r[z] != null);
      const moved = rows.length ? Math.abs(rows[rows.length - 1][z] - rows[0][z]) : 0;
      const keys = st.events.filter(e => e[2] === 'ArrowUp').map(e => e[1]).join(',');
      check('state', rows.length > 20 && moved > 30 && st.ini.filter(Boolean).length > 100 && meta.frames.every(f => f.st >= -1), `${rows.length} rows of ${st.cols.length - 1} values, player moved ${moved.toFixed(0)} in z, ArrowUp events ${keys}`);
      const v2 = await b.newPage({ viewport: { width: 1400, height: 800 } });
      v2.on('pageerror', e => console.log('viewer error:', e.message));
      await v2.goto(`http://127.0.0.1:${port}/css-fps/tools/rec/view.html#${name}`);
      await v2.waitForFunction(() => document.getElementById('img').complete && document.getElementById('img').naturalWidth > 0 && /\d+\/\d+/.test(document.getElementById('pos').textContent), null, { timeout: 15000 });
      await v2.keyboard.press('Home'); await v2.keyboard.press('Shift+ArrowRight'); await v2.keyboard.press('m');
      await v2.fill('#note', 'test note'); await v2.click('#imgbox');
      await v2.keyboard.press('Control+s');
      await v2.waitForFunction(() => /saved/.test(document.getElementById('saved').textContent), null, { timeout: 5000 }).catch(() => {});
      const notes = fs.existsSync(path.join(dir, 'notes.json')) && JSON.parse(fs.readFileSync(path.join(dir, 'notes.json'), 'utf8'));
      const shown = await v2.textContent('#pos'), stTxt = await v2.textContent('#state');
      check('viewer', notes && notes.note === 'test note' && notes.marks.length === 1 && notes.marks[0].f === 'f0011.jpg' && /player/.test(stTxt),
        `${shown.trim()}; notes ${JSON.stringify(notes)}`);
      const out = execFileSync('node', [path.join(__dirname, 'repro.js'), dir, '11', 'out/cascade.html'], { encoding: 'utf8' });
      check('repro', /pose\.js out\/cascade\.html .*:ex=.*iPAs=/.test(out), out.split('\n')[0]);
      if (process.env.KEEP) console.log('kept', dir);
    } else check('frames', false, 'no frames.json');
  } catch (e) { check('harness', false, e.message.split('\n')[0] + (b.contexts()[0] ? ' · status: ' + await b.contexts()[0].pages()[0].textContent('#status').catch(() => '?') : '')); }
  await b.close(); srv.kill();
  if (!process.env.KEEP) fs.rmSync(cap, { recursive: true, force: true });
  V.done();
})().catch(V.crash);
