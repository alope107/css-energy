// runid.js [profile|-] [script|VAR]... — print what a check depends on outside the repo: the Node and Python versions,
// for a browser profile (browser.js) the Playwright package version and the Chromium executable and version it
// launches (for `firefox` and `webkit`, the browser css-physics/tools/lib/physics.js launches with BROWSER=…), the headless
// shell too if a script loads pump.js (its pages run there, unless PUMP=0), then
// the value of each environment variable named, or read by name in a script given or any repo file a .js script given
// loads (deps.js): process.env.X, envArgs('X'), os.environ['X'], os.environ.get('X'), either quote. shared/make/checks.mk keeps this
// output in a file it rewrites only when it changes, so a check's result goes out of date when any of it does.
const path = require('path'), fs = require('fs'), { execFileSync } = require('child_process');
const { profile, PROFILES, IMAGE_CHROME, imageBrowser } = require('./browser.js');
const [name = '-', ...rest] = process.argv.slice(2);
const READ = /process\.env\.([A-Z_][A-Z0-9_]*)|envArgs\(['"]([A-Z_][A-Z0-9_]*)['"]|environ(?:\.get\(|\[)['"]([A-Z_][A-Z0-9_]*)['"]/g;
const isFile = a => fs.existsSync(a) && fs.statSync(a).isFile();
const files = require('./deps.js').closure(rest.filter(isFile));
const vars = [...new Set([...files.flatMap(f => [...fs.readFileSync(f, 'utf8').matchAll(READ)].map(m => m[1] || m[2] || m[3])),
  ...rest.filter(a => !isFile(a))])].sort();
const run = (f, a) => { try { return execFileSync(f, a, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim(); } catch { return 'none'; } };

(async () => {
  const out = [`node ${process.version}`, `python ${run('python3', ['-VV']).replace(/\n/g, ' ')}`];
  if (name === 'firefox') {           // as physics.js picks it: FIREFOX, Playwright's own, else the image's newest
    const from = { paths: [process.cwd(), path.join(__dirname, '..', '..', 'css-physics')] };
    const pw = require(require.resolve('playwright', from));
    let exe = process.env.FIREFOX || pw.firefox.executablePath();
    if (!fs.existsSync(exe)) exe = imageBrowser('firefox') || 'none';
    out.push(`playwright ${require(require.resolve('playwright/package.json', from)).version}`, `browser ${exe} ${run(exe, ['--version'])}`);
  } else if (name === 'webkit') {     // as webkit.js picks it: WEBKIT (a Safari version or a path), Playwright's own, else the image's newest
    const w = require('./webkit.js').resolve(), dir = path.dirname(require.resolve(w.playwright));
    const mb = path.join(path.dirname(w.exe), 'minibrowser-wpe', 'MiniBrowser');   // pw_run.sh has no --version (Linux builds)
    out.push(`playwright ${JSON.parse(fs.readFileSync(path.join(dir, 'package.json'), 'utf8')).version}`,
      `browser ${w.exe}${w.build ? ` r${w.build.build}` : ''} ${run(fs.existsSync(mb) ? mb : w.exe, ['--version'])}`);
  } else if (name === 'safari') {     // safaridriver on the Mac host (safari.js): the version a session reports
    const S = require('./safari.js');
    let ver = 'none';
    try { const b = await S.launch(); await b.newPage(); ver = b.version(); await b.close(); } catch (e) {}
    out.push(`browser safari ${ver}`);
  } else if (name === 'lab') {        // the device lab (lab.js): what is connected, and which of it the check runs on (LAB_DEVICE)
    let on = []; try { on = await require('./lab.js').devices(); } catch (e) {}
    out.push(...on.length ? on.map(d => `device ${d.name}, ${d.version}, ${d.screen}: ${d.ua}`).sort() : ['device none']);
  } else if (name !== '-') {
    const B = profile(name), P = PROFILES[name];
    const pkg = require.resolve(`${P.pkg}/package.json`, { paths: [process.cwd(), path.join(__dirname, '..', '..', P.home)] });
    let exe = await B.executablePath();
    if (!exe) { exe = B.chromium.executablePath(); if (!fs.existsSync(exe)) exe = IMAGE_CHROME; }    // as launch() falls back
    out.push(`${P.pkg} ${require(pkg).version}`, `browser ${fs.realpathSync(exe)} ${run(exe, ['--version'])}`);
    const shell = files.some(f => path.basename(f) === 'pump.js') && profile('pump').shell();
    if (shell) out.push(`headless shell ${fs.realpathSync(shell)} ${run(shell, ['--version'])}`);
  }
  for (const v of vars) out.push(`${v}=${process.env[v] ?? ''}`);
  console.log(out.join('\n'));
})();
