// repro.js captures/<name> <frame> [page]: a captured frame's state as a start for the harness. Prints the frame's
// #INI values (every register the engine starts from, as tools/lib.js openAt takes them) and the camera, as
// experiments/pose.js takes a pose; RUN=1 runs pose.js with them (out/pose/<name>-<frame>.png: the frame redrawn in
// headless Chromium, the camera held still; GPU=1 for GPU compositing). <frame>: 42 or f0042. Harness only.
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');
const [dir, fa, pageArg] = process.argv.slice(2);
if (!dir || !fa) { console.error('usage: node tools/rec/repro.js captures/<name> <frame> [page]'); process.exit(2); }
const meta = JSON.parse(fs.readFileSync(path.join(dir, 'frames.json'), 'utf8'));
const st = JSON.parse(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'));
const k = meta.frames.findIndex(f => f.f === (/^f/.test(fa) ? fa.replace(/(\.jpg)?$/, '.jpg') : `f${String(+fa).padStart(4, '0')}.jpg`));
if (k < 0) { console.error('no frame ' + fa); process.exit(2); }
const f = meta.frames[k], row = st.rows[f.st];
if (!row) { console.error('no state for ' + f.f); process.exit(1); }
const get = n => row[st.cols.indexOf(n)];
const ini = st.cols.map((c, j) => [st.ini && st.ini[j], row[j]]).filter(([n, v]) => n && v != null);
// (the yaw is the view's, --vyt: pose.js holds --yp, the facing a portal pass adds, at 0, so --yo alone (YT) is off by
// YP: a quarter turn after a wall-to-wall pass)
const pose = [['ex', 'cam.ex'], ['ey', 'cam.ey'], ['ez', 'cam.ez'], ['yaw', 'cam.vyt'], ['pitch', 'cam.cpt'], ['roll', 'cam.crr']].filter(([, c]) => get(c) != null).map(([k, c]) => `${k}=${get(c)}`);
const spec = [...pose, ...ini.map(([n, v]) => `${n}=${v}`)].join(',');
const page = pageArg || meta.page.replace(/^css-fps\//, '');
const name = `${path.basename(dir)}-${f.f.replace('.jpg', '')}`;
console.log(`${f.f} at ${f.t} ms, state row ${f.st} (${row[0]} ms); page ${page}`);
console.log(`node experiments/pose.js ${page} ${name}:${spec}`);
if (process.env.RUN) execFileSync('node', ['experiments/pose.js', page, `${name}:${spec}`], { stdio: 'inherit', cwd: path.resolve(__dirname, '../..') });
