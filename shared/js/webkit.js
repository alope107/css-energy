// webkit.js — WebKit for the harness scripts: the builds that stand for the Safari versions people run, and what WebKit's
// compositor really draws (harness only: the pages never run script).
//
//   const W = require('../../shared/js/webkit.js');
//   const b = await W.launch();                     // WEBKIT=26.4 | trunk | /path/pw_run.sh, else Playwright's own build
//   const p = await b.newPage({viewport}); …        // a Playwright browser: everything as usual
//   await W.picture(p, {path: 'x.png'});            // the composited frame, 3D and all (page.screenshot() flattens it)
//
// WEBKIT=<version>: a build of shared/webkits.py's (`python3 shared/webkits.py` lists them, `get <version>` fetches one into
// ~/webkits/<name>/; WEBKITS=dir if they're elsewhere). 26.6 and 26.5 find 26.4's build: the same WebKit branch. Each is
// driven by the playwright-core of its own time, kept beside it: today's speaks a protocol the old builds don't know.
// WEBKIT=/path: that build's pw_run.sh, driven by the calling project's Playwright (or a playwright-core beside it).
// Without WEBKIT: the calling project's Playwright and its own build, else the newest in the devcontainer image's
// /ms-playwright. Headless it is the WPE port, headed GTK.
const fs = require('fs'), path = require('path'), os = require('os');
const { imageBrowser } = require('./browser.js');
const HOME = process.env.WEBKITS || path.join(os.homedir(), 'webkits');

// the installed builds: [{name, safari: [versions], dir, exe, core, build}], by webkits.py's manifest in each directory
function installed() {
  let ds; try { ds = fs.readdirSync(HOME); } catch (e) { return []; }
  return ds.map(d => path.join(HOME, d)).filter(d => fs.existsSync(path.join(d, 'webkit.json')))
    .map(dir => ({ ...JSON.parse(fs.readFileSync(path.join(dir, 'webkit.json'), 'utf8')), dir, exe: path.join(dir, 'build', 'pw_run.sh'), core: path.join(dir, 'playwright-core') }));
}

// the calling project's playwright (or playwright-core), as browser.js finds it
function projectPlaywright() {
  const paths = [process.cwd(), require.main && require.main.path, path.join(__dirname, '..', '..', 'css-physics')].filter(Boolean);
  for (const n of ['playwright', 'playwright-core']) try { return require.resolve(n, { paths }); } catch (e) {}
  throw new Error('webkit.js: no playwright here (npm install in css-physics)');
}

// what WEBKIT names: {exe, playwright (the module to require), label, build (webkits.py's manifest, if it is one of its builds)}
function resolve(want = process.env.WEBKIT) {
  if (want && !want.includes('/')) {
    const all = installed(), b = all.find(b => b.name === want) || all.find(b => b.safari.includes(want));
    if (!b) throw new Error(`webkit.js: no WebKit for WEBKIT=${want} in ${HOME} (${all.map(b => b.name).join(', ') || 'none installed'}): python3 shared/webkits.py get ${want}`);
    return { exe: b.exe, playwright: b.core, label: `WebKit for Safari ${b.name} (Playwright's r${b.build})`, build: b };
  }
  if (want) {
    const own = path.join(path.dirname(want), 'playwright-core');
    return { exe: want, playwright: fs.existsSync(own) ? own : projectPlaywright(), label: want };
  }
  const pw = projectPlaywright(); let exe = require(pw).webkit.executablePath();
  if (!fs.existsSync(exe)) { const alt = imageBrowser('webkit'); if (alt) return { exe: alt, playwright: pw, label: alt, fallback: true }; }
  return { exe, playwright: pw, label: exe };
}

// a browser (Chromium's flags are dropped)
function launch({ args, extraArgs, ...opts } = {}) {
  const w = resolve();
  if (w.fallback) console.error(`webkit.js: Playwright's own WebKit isn't installed; using ${w.exe} (WEBKIT=26.4 …: a Safari's, shared/webkits.py)`);
  return require(w.playwright).webkit.launch({ ...opts, executablePath: w.exe }).then(b => named(b, w));
}
// (what the checks print: version() is Playwright's guess, 26.0 for the first year's builds)
function named(b, w) {
  if (w.build) { const v = b.version(), n = w.build.name; b.version = () => (n === 'trunk' ? `${v} (trunk, r${w.build.build})` : `${n} (r${w.build.build})`); }
  return b;
}
function launchPersistentContext(dir, { args, extraArgs, ...opts } = {}) {
  const w = resolve();
  return require(w.playwright).webkit.launchPersistentContext(dir, { headless: true, ...opts, executablePath: w.exe });
}

// The page as WebKit's compositor draws it, as a PNG (or JPEG) buffer. page.screenshot() paints the page again in
// software and flattens every 3D scene; the inspector's screencast (what recordVideo encodes) sends the composited frames
// themselves, as JPEG. It sends one at once and then one per frame drawn, so: let what the caller changed be drawn (two
// animation frames), start it, and take the newest frame of the next `settle` ms (a page that moves goes on moving).
// opts: path (.png or .jpg), quality (JPEG, 100), settle (ms, 60), scale: the frame's pixels per CSS px (the page's device
// scale), raw: return {width, height, data (RGBA)} instead.
async function picture(p, { path: out, quality = 100, settle = 60, scale, raw } = {}) {
  const impl = p._connection.toImpl(p), wk = impl.delegate || impl._delegate, s = wk._pageProxySession;
  if (!s) throw new Error('webkit.js: picture() takes a page of a WebKit browser that runs in this process');
  const v = p.viewportSize(), dpr = scale || await p.evaluate(() => devicePixelRatio);
  await p.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  let last, got; const first = new Promise(r => got = r);
  const on = e => { last = e; got(); if (gen !== undefined) s.sendMayFail('Screencast.screencastFrameAck', { generation: gen }); };
  let gen; s.on('Screencast.screencastFrame', on);
  try {
    ({ generation: gen } = await s.send('Screencast.startScreencast', { quality, width: Math.round(v.width * dpr), height: Math.round(v.height * dpr), toolbarHeight: 0 }));
    if (last) s.sendMayFail('Screencast.screencastFrameAck', { generation: gen });
    await Promise.race([first, new Promise((r, bad) => setTimeout(() => bad(new Error('webkit.js: no frame in 10 s')), 10000).unref())]);
    await new Promise(r => setTimeout(r, settle));
  } finally { await s.sendMayFail('Screencast.stopScreencast'); (s.off || s.removeListener).call(s, 'Screencast.screencastFrame', on); }
  let buf = Buffer.from(last.data, 'base64');
  if (raw || !out || /\.png$/i.test(out)) {       // (the decoder and encoder Playwright compares screenshots with)
    const { jpegjs, PNG } = require(path.join(path.dirname(require.resolve('playwright-core/package.json', { paths: [projectPlaywright()] })), 'lib', 'utilsBundle.js'));
    const { width, height, data } = jpegjs.decode(buf, { maxMemoryUsageInMB: 2048 });
    if (raw) return { width, height, data };
    buf = PNG.sync.write(Object.assign(new PNG({ width, height }), { data }));
  }
  if (out) fs.writeFileSync(out, buf);
  return buf;
}

module.exports = { HOME, installed, resolve, launch, launchPersistentContext, picture };
