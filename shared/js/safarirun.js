#!/usr/bin/env node
// safarirun.js — one session with the Mac's own Safari: every check that runs in it, and pictures, into one folder (harness
// only; what to do on the Mac: ../SAFARI.md).
//
//   node shared/js/safarirun.js                    all of it (~10 min), into safari-runs/<time>/: open its index.html
//   node shared/js/safarirun.js engine pictures    these steps only: engine, mouse, smoke, talk, pictures
//   … pictures --page talk,neon                    these pages only: tower, rain, pencil, neon, widgets, talk, css-fps
//   node shared/js/safarirun.js --out DIR          another folder (under the main checkout: Safari loads one page from it)
//   node shared/js/safarirun.js --standin 26.4     without a Mac: that WebKit build's MiniBrowser (GTK, on a virtual screen)
//                                                  behind its own WebDriver, to try this file and safari.js (its screenshots
//                                                  flatten 3D; Safari's are the window server's)
//
// It waits for safaridriver, saying what to type on the Mac, starts the repo-root server if :8765 is silent, builds the pages,
// and runs step after step, one Safari window at a time:
//   engine    the version, and which build of ../webkits.py behaves like it (its features, and the WebKit bugs the projects
//             work around): the one to go on with here afterwards, WEBKIT=…
//   mouse     what the mouse's slider in css-physics needs (../../css-physics/src/webkit_mouse.py), and the bugs behind it
//   smoke     css-physics's tools/smoke.sh 16
//   talk      the talk's page (make talk-check)
//   pictures  the pages at rest, in Safari and, beside it, in the matching WebKit build and in Chromium: what is missing or
//             flat shows at a glance
// results.txt has every PASS and FAIL line, <step>.log all a step printed. Exit 1 if anything failed.
const fs = require('fs'), path = require('path'), { spawn, spawnSync } = require('child_process');
const TOP = path.join(__dirname, '..', '..'), PHYS = path.join(TOP, 'css-physics'), FPS = path.join(TOP, 'css-fps');
const VIEW = { width: 1000, height: 800 };
// the pages the pictures step takes: [name, file, ms of physics first, a scene or style to pick]
const PAGES = [['tower', 'css-physics/out/safari.html', 4000], ['rain', 'css-physics/out/safari.html', 4000, 'sc-rain'], ['pencil', 'css-physics/out/safari.html', 3000, 'a-pencil'],
  ['neon', 'css-physics/out/safari.html', 3000, 'a-neon'], ['widgets', 'css-physics/out/safari.html', 3000, 'a-widgets'], ['talk', 'css-physics/out/talk.html', 6500], ['css-fps', 'css-fps/out/cascade.html', 3000]];
const STEPS = ['engine', 'mouse', 'smoke', 'talk', 'pictures'];
const some = names => PAGES.filter(([n]) => !names || names.split(',').includes(n));
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---- `--shots DIR`: the pictures, in the browser BROWSER names (a process of its own for each) ---------------------------
async function shots(dir) {
  const L = require(path.join(PHYS, 'tools', 'lib', 'physics.js')), W = require('./webkit.js'), br = process.env.BROWSER || 'chromium';
  const b = await L.launch();
  for (const [name, file, ms, pick] of some(process.env.SHOTS)) try {
    const p = await b.newPage({ viewport: VIEW }); await p.goto(L.fileUrl(path.join(TOP, file)));
    // (a real press, on for two frames: the label's :active is what puts the bodies in the scene's start places)
    if (pick) { const l = await p.locator(`[for=${pick}]`).boundingBox(); await p.mouse.move(l.x + l.width / 2, l.y + l.height / 2); await p.mouse.down();
      await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(0))))); await p.mouse.up(); }
    const t = await L.waitPhys(p, ms), out = path.join(dir, `${name}-${br}.png`);
    if (br === 'webkit') await W.picture(p, { path: out }); else await p.screenshot({ path: out });
    console.log(`PASS picture ${name}: ${path.basename(out)}, after ${Math.round(t.wall)} ms, ${(1000 * t.frames / t.wall).toFixed(0)} frames/s`);
    await p.close();
  } catch (e) { console.log(`FAIL picture ${name}: ${String(e.message).split('\n')[0]}`); process.exitCode = 1; }
  await b.close();
}

// ---- a stand-in for the Mac: the build's WebKitWebDriver on a virtual X screen ------------------------------------------
async function standin(name) {
  const w = require('./webkit.js').installed().find(b => b.name === name || b.safari.includes(name));
  if (!w) throw new Error(`no WebKit for ${name} (python3 shared/webkits.py get ${name})`);
  const D = path.join(w.dir, 'build', 'minibrowser-gtk');
  if (!fs.existsSync(path.join(D, 'WebKitWebDriver'))) throw new Error(`the build for ${w.name} came without a WebDriver (26.0 to 26.4 have one)`);
  const port = 4400 + Math.floor(Math.random() * 90) * 2 + 1;      // (the next one is for BiDi)
  const x = spawn('Xvfb', ['-displayfd', '3', '-screen', '0', '1600x1300x24', '-nolisten', 'tcp'], { stdio: ['ignore', 'ignore', 'ignore', 'pipe'] });
  const display = await new Promise((r, bad) => { x.once('error', bad); x.once('exit', () => bad(new Error('Xvfb exited'))); x.stdio[3].once('data', d => r(`:${String(d).trim()}`)); });
  const d = spawn(path.join(D, 'WebKitWebDriver'), [`--port=${port}`], { stdio: 'ignore', env: { ...process.env, DISPLAY: display, GDK_BACKEND: 'x11' } });
  process.env.SAFARIDRIVER = `http://127.0.0.1:${port}`;
  process.env.SAFARI_CAPS = JSON.stringify({ 'webkitgtk:browserOptions': { binary: path.join(D, 'MiniBrowser'), args: ['--automation'] } });
  return () => { d.kill(); x.kill(); fs.rmSync(require('./safari.js').SESSION_FILE, { force: true }); };
}

// ---- the session -----------------------------------------------------------------------------------------------------------
async function main() {
  const args = process.argv.slice(2), opt = n => { const i = args.indexOf(n); return i < 0 ? null : args.splice(i, 2)[1]; };
  const outArg = opt('--out'), alt = opt('--standin'), pages = opt('--page'), want = args.length ? args : STEPS;
  const usage = m => { console.log(`safarirun.js: ${m}`); process.exit(2); };
  if (!some(pages).length) usage(`no page ${pages} (${PAGES.map(([n]) => n).join(', ')})`);
  const odd = want.filter(s => !STEPS.includes(s)); if (odd.length) usage(`no step ${odd.join(', ')} (${STEPS.join(', ')})`);
  const out = path.resolve(outArg || path.join(TOP, 'safari-runs', new Date().toISOString().slice(0, 16).replace(':', ''))); fs.mkdirSync(out, { recursive: true });
  const stop = []; const end = () => { for (const f of stop.splice(0)) f(); }; process.on('exit', end);
  for (const s of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(s, () => process.exit(130));      // (by default they'd skip 'exit')
  if (alt) stop.push(await standin(alt));
  const S = require('./safari.js'), C = require('./webkitcheck.js');
  const lines = [], logs = {};
  // (every PASS and FAIL line but a check's own totals, which count these)
  const say = (step, text) => { for (const l of text.split('\n')) { if (!l.trim()) continue; console.log(l); (logs[step] = logs[step] || []).push(l);
    fs.appendFileSync(path.join(out, `${step}.log`), l + '\n'); if (/^(PASS|FAIL) (?!\d)/.test(l) && !/^FAIL \d+ of/.test(l)) lines.push([step, l]); } };
  const ok = (step, name, cond, detail) => say(step, `${cond ? 'PASS' : 'FAIL'} ${name}: ${detail}`);

  // the driver
  for (let said = false; ; ) {
    try { await S.wd('GET', '/status'); break; } catch (e) {
      if (!said) console.log(`${String(e.message).split('\n')[0]}\n\nOn the Mac, in Terminal (it also keeps the display awake: a page nobody can see draws no frames):\n\n  caffeinate -d safaridriver -p 4444\n\n` +
        'The first time ever: Safari > Settings > Advanced > "Show features for web developers", Develop > Allow Remote Automation, then `safaridriver --enable`.\nWaiting for it …');
      said = true; await sleep(2000);
    }
  }
  // the server Safari loads the pages from, through VS Code's forwarding of the port
  const answers = () => new Promise(r => require('http').get('http://127.0.0.1:8765/', q => { q.resume(); r(true); }).on('error', () => r(false)));
  if (!process.env.SERVE && !await answers()) {
    const root = S.ROOT, srv = spawn('python3', ['-m', 'http.server', '8765', '--bind', '127.0.0.1', '--protocol', 'HTTP/1.1', '--directory', root], { stdio: 'ignore' });
    stop.push(() => srv.kill()); for (let k = 0; k < 50 && !await answers(); k++) await sleep(100);
    console.log(`serving ${root} on :8765 for the session${alt ? '' : ' (VS Code\'s Ports panel must list 8765)'}`);
  }
  // a command, its output to `got` in whole lines; in a process group of its own, which goes when this does (make's tools and
  // their browsers would outlive it)
  const child = (cmd, cwd, env, got) => new Promise(r => {
    const c = spawn(cmd[0], cmd.slice(1), { cwd, env: { ...process.env, ...env }, stdio: ['ignore', 'pipe', 'pipe'], detached: true }); let rest = '';
    const kill = () => { try { process.kill(-c.pid); } catch (e) {} }; stop.push(kill);
    const more = d => { rest += d; const i = rest.lastIndexOf('\n'); if (i >= 0) { got(rest.slice(0, i)); rest = rest.slice(i + 1); } };
    c.stdout.on('data', more); c.stderr.on('data', more);
    c.on('error', e => { more(`${e.message}\n`); r(-1); });
    c.on('close', code => { if (rest) got(rest); stop.splice(stop.indexOf(kill), 1); r(code); });
  });
  // a step's: its log
  const run = async (step, cmd, cwd, env = {}) => { const code = await child(cmd, cwd, env, t => say(step, t));
    if (code && !(logs[step] || []).some(l => l.startsWith('FAIL'))) say(step, `FAIL ${step}: exit ${code}, no verdict`); };
  const need = { smoke: [[['make', '-k', '-s', '-j2', 'pages', 'N=16'], PHYS]], talk: [[['make', '-s', 'talk'], PHYS]],
    pictures: [[['make', '-s', 'talk'], PHYS], [['python3', 'src/build3d.py', 'out/safari.html'], PHYS, { COUNTS: '16', PLAIN: '1' }], [['make', '-s', 'page'], FPS]] };
  const built = new Set();
  for (const s of want) for (const [cmd, cwd, env] of need[s] || []) if (!built.has(cmd.join())) { built.add(cmd.join());
    let said = ''; if (await child(cmd, cwd, env || {}, t => said += t + '\n')) say('build', `${said}FAIL build ${cmd.join(' ')}`); }
  const safari = { BROWSER: 'safari' };
  let like = alt, version = '';
  const page = async (html, name, f) => {      // (a page of this file's: written to the folder, so the server has it)
    const file = path.join(out, name); fs.writeFileSync(file, html);
    const b = await S.launch(), p = await b.newPage({ viewport: VIEW }); try { await p.goto(file); version = b.version(); return await f(p); } finally { await b.close(); }
  };

  // (the pictures need to know which build to compare with)
  if (want.includes('engine') || want.includes('pictures')) await page(C.PAGE, 'engine.html', async p => {
    const has = await C.features(p), got = await C.bugs(p);
    const fit = C.NAMES.map(n => [n, C.against(n, has, got)]).map(([n, d]) => [n, d.late.length + d.lost.length + d.wrong.length, d]).sort((a, b) => a[1] - b[1])[0];
    like = like || fit[0]; if (!want.includes('engine')) return;
    ok('engine', 'engine', fit[1] === 0, `Safari ${version}: ${has.length} of ${Object.keys(C.FEATURES).length} features; ` + (fit[1] === 0 ? `the same features and bugs as WEBKIT=${fit[0]} here`
      : `nearest to WEBKIT=${fit[0]}, but: ${[...fit[2].late.map(k => `has ${k}`), ...fit[2].lost.map(k => `lacks ${k}`), ...fit[2].wrong.map(k => `${k}: ${got[C.BUGS[k][0]][0] ? 'there' : 'gone'}`)].join('; ')}`));
    for (const [n, [k]] of Object.entries(C.BUGS)) say('engine', `     ${n}: ${got[k][0] ? 'there' : 'gone'} (${got[k][1]})`);
  }).catch(e => ok('engine', 'engine', false, e.message));

  if (want.includes('mouse')) await page(MOUSE, 'mouse.html', async p => {
    const read = () => p.evaluate(() => ({ cell: [...document.querySelectorAll('.g i')].findIndex(e => e.matches(':hover')), active: document.getElementById('fg').matches(':active'),
      latch: getComputedStyle(document.querySelector('.x')).width === '77px', v: +document.getElementById('fg').value }));
    await p.mouse.move(50, 50); await sleep(100); const h0 = await read(); await p.mouse.down(); await sleep(100); await p.mouse.move(350, 50); await sleep(150); const h1 = await read(); await p.mouse.up();
    await p.mouse.move(100, 180); await p.mouse.down(); await sleep(600); const a1 = await read(); await p.mouse.move(300, 190); await sleep(150); const a2 = await read();
    await p.mouse.move(700, 400); await sleep(150); const a3 = await read(); await p.mouse.up(); await sleep(150); const a4 = await read();
    ok('mouse', 'mouse latch', a1.latch && a2.latch && a3.latch && !a4.latch, `a class from the slider's mousedown to its mouseup: ${[a1, a2, a3, a4].map(r => r.latch ? 'on' : 'off').join(', ')} (0.6 s after the press, moved, off the slider, released)`);
    ok('mouse', 'mouse slider', Math.abs(a1.v - .25) < .02 && Math.abs(a2.v - .75) < .02, `its value follows the pointer: ${a1.v.toFixed(3)}, then ${a2.v.toFixed(3)} (at 0.25 and 0.75 of it)`);
    say('mouse', `     :hover while a button is down (webkit.org/b/195832): ${h0.cell === 0 && h1.cell === 3 ? 'follows: gone' : `stays: there (cell ${h1.cell} at the pointer's 3)`}`);
    say('mouse', `     :active 0.6 s after a press without a move (webkit.org/b/334059): ${a1.active ? 'kept: gone' : 'lost: there'}`);
  }).catch(e => ok('mouse', 'mouse', false, e.message));

  if (want.includes('smoke')) await run('smoke', ['bash', 'tools/smoke.sh', '16'], PHYS, { ...safari, RERUN: '1' });
  if (want.includes('talk')) await run('talk', ['make', 'talk-check'], PHYS, { ...safari, RERUN: '1' });
  if (want.includes('pictures')) {
    const me = [process.execPath, __filename, '--shots', out], SHOTS = pages || '';
    await run('pictures', me, TOP, { ...safari, SHOTS });
    // (beside them; not the step's verdict)
    const plain = { SAFARI_CAPS: '', SAFARIDRIVER: '', SHOTS };
    for (const env of [like && { BROWSER: 'webkit', WEBKIT: like }, { BROWSER: 'chromium' }].filter(Boolean)) {
      const note = t => fs.appendFileSync(path.join(out, 'pictures.log'), t + '\n'); note(`-- ${env.BROWSER} ${env.WEBKIT || ''}`);
      await child(me, TOP, { ...plain, ...env }, note); }
  }
  end();

  const bad = lines.filter(([, l]) => l.startsWith('FAIL')), sum = bad.length ? `FAIL ${bad.length} of ${lines.length}` : `PASS ${lines.length}/${lines.length}`;
  const head = `Safari ${version || '(version not read)'}${alt ? ` — a stand-in: WebKitGTK of WEBKIT=${alt}` : ''}, ${new Date().toISOString().slice(0, 16)}, ${spawnSync('git', ['log', '-1', '--format=%h %s'], { cwd: TOP, encoding: 'utf8' }).stdout.trim()}`;
  fs.writeFileSync(path.join(out, 'results.txt'), [head, ...lines.map(([s, l]) => `${s.padEnd(9)}${l}`), sum, ''].join('\n'));
  const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;'), cell = f => fs.existsSync(path.join(out, f)) ? `<a href="${f}"><img src="${f}"></a>` : '—';
  fs.writeFileSync(path.join(out, 'index.html'), `<!doctype html><meta charset=utf-8><title>${esc(head)}</title>
<style>body{font:14px/1.45 system-ui,sans-serif;margin:20px}pre{white-space:pre-wrap}.f{color:#b3261e}img{width:100%;display:block}td,th{width:32%;vertical-align:top;text-align:left}td:first-child,th:first-child{width:4%}</style>
<h1>${esc(sum)}</h1><p>${esc(head)}</p><pre>${lines.map(([s, l]) => `<span${l.startsWith('FAIL') ? ' class=f' : ''}>${s.padEnd(9)}${esc(l)}</span>`).join('\n')}</pre>
<p>${Object.keys(logs).map(s => `<a href="${s}.log">${s}.log</a>`).join(' · ')}</p>
${want.includes('pictures') ? `<table><tr><th><th>Safari<th>WebKit here (WEBKIT=${like})<th>Chromium${some(pages).map(([n]) => `<tr><td>${n}${['safari', 'webkit', 'chromium'].map(b => `<td>${cell(`${n}-${b}.png`)}`).join('')}`).join('\n')}</table>` : ''}`);
  console.log(`${sum}\n${path.join(out, 'results.txt')}\n${path.join(out, 'index.html')}`);
  process.exit(bad.length ? 1 : 0);
}
const MOUSE = `<!doctype html><meta charset=utf-8><style>
body{margin:0;-webkit-user-select:none}.g{display:grid;grid:100px/repeat(4,100px)}.g i{background:#ddd;outline:1px solid #999}.g i:hover{background:#4a4}
input{display:block;margin:30px 0 0;width:400px;height:60px;-webkit-appearance:none;background:#ddd}input::-webkit-slider-thumb{-webkit-appearance:none;width:2px;height:60px;background:#000}
.tl{position:absolute;width:0;height:0}.x{width:20px;height:20px;background:#c00}.on~.x{width:77px;background:#4a4}</style>
<div class=g><i></i><i></i><i></i><i></i></div>
<svg class="tl"><set attributeName="class" to="tl on" begin="fg.mousedown" end="fg.mouseup+0.001s"/></svg>
<input type=range id=fg min=0 max=1 step=any><div class=x></div>`;

const i = process.argv.indexOf('--shots');
(i > 0 ? shots(process.argv[i + 1]) : main()).catch(e => { console.log(`FAIL safarirun: ${e.stack}`); process.exit(2); });
