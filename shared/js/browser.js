// browser.js — headless Chromium for the projects' harness scripts (harness only: the pages never run script).
//
//   const B = require('../../shared/js/browser.js').profile('physics');
//   const b = await B.launch();                       // profile flags; {args: [...]} replaces them, {extraArgs} appends
//   const c = await B.launchPersistentContext(dir, {viewport});    // the same, on a profile directory kept between runs
//   const p = await B.open(b, 'out/p16.html', {viewport: {width: 1000, height: 900}});
//
// Each project launches with its own flags, kept here as named profiles so that every number in its
// docs/BENCHMARKS.md stays comparable. --disable-gpu changes the raster and compositor path: don't merge the
// profiles without re-measuring both projects' baselines.
//   physics  css-physics/tools: npm `playwright`; CHROME=/path, else Playwright's own Chromium; --no-sandbox
//   pump     pump.js, frames issued by the harness: the headless shell of the Chrome `physics` runs
//   fontcpu  js-minus-js: npm `playwright-core`; CHROME=/path, else @sparticuz/chromium on Linux x64 (its only
//            build), else Playwright's own Chromium; --no-sandbox --no-proxy-server --disable-gpu
// Without CHROME, when Playwright's own browser isn't installed (the npm package can be newer than the devcontainer's
// Playwright image, which only has the builds of its own version), both launches fall back to the image's Chromium,
// IMAGE_CHROME: the binary the devcontainer's CHROME points at anyway. It says so on stderr.
// The npm packages resolve from the running tool's own project, so each project keeps its own node_modules; a tool
// outside the projects (engine/) gets the profile's own project's (physics: css-physics, fontcpu: js-minus-js).
const fs = require('fs'), path = require('path'), url = require('url');
const ROOT = path.join(__dirname, '..', '..');
const IMAGE_CHROME = '/usr/local/bin/chromium';   // .devcontainer/Dockerfile links it to the image's Chromium
// The newest Firefox or WebKit in the devcontainer image's /ms-playwright, else undefined: what css-physics's
// BROWSER=firefox|webkit falls back to when Playwright's own build isn't installed (runid.js reports the same pick).
const IMAGE_BROWSERS = { firefox: 'firefox/firefox', webkit: 'pw_run.sh' };
function imageBrowser(kind) {
  try {
    return fs.readdirSync('/ms-playwright').filter(d => new RegExp(`^${kind}-\\d+$`).test(d))
      .sort((a, b) => b.split('-')[1] - a.split('-')[1]).map(d => `/ms-playwright/${d}/${IMAGE_BROWSERS[kind]}`).find(f => fs.existsSync(f));
  } catch (e) { return undefined; }
}

function load(name, home) {
  const paths = [require.main && require.main.path, path.join(ROOT, home)].filter(Boolean);
  return require(require.resolve(name, { paths }));
}

const PROFILES = {
  physics: {
    pkg: 'playwright', home: 'css-physics',
    args: ['--no-sandbox'],
    executablePath: async () => process.env.CHROME || undefined,
  },
  fontcpu: {
    pkg: 'playwright-core', home: 'js-minus-js',
    args: ['--no-sandbox', '--no-proxy-server', '--disable-gpu'],
    executablePath: async () => {
      if (process.env.CHROME) return process.env.CHROME;
      if (process.platform !== 'linux' || process.arch !== 'x64') return undefined;
      const m = await import(url.pathToFileURL(require.resolve('@sparticuz/chromium', { paths: [path.join(ROOT, 'js-minus-js')] })).href);
      return m.default.executablePath();
    },
  },
  // pump.js: frames issued by the harness. Only the headless shell has begin-frame control; its compositor thread's
  // scrolling and animations go to the main thread, or they'd run on a clock of their own
  pump: {
    pkg: 'playwright', home: 'css-physics',
    args: ['--no-sandbox', '--enable-begin-frame-control', '--run-all-compositor-stages-before-draw', '--disable-new-content-rendering-timeout',
      '--disable-threaded-animation', '--disable-threaded-scrolling', '--disable-checker-imaging'],
    executablePath: async () => headlessShell() || undefined,
  },
};

// The headless shell that goes with the Chrome the checks run: SHELL_BIN, else CHROME's own (Playwright's folders and
// Chrome for Testing's both have it beside the browser), else the image's. null: there's none (macOS has no begin-frame
// control either).
function headlessShell() {
  if (process.platform !== 'linux') return null;
  if (process.env.SHELL_BIN) return process.env.SHELL_BIN;
  const shell = 'chrome-headless-shell-linux64/chrome-headless-shell';
  for (const c of process.env.CHROME ? [process.env.CHROME] : [playwrightChromium(), IMAGE_CHROME]) {
    let p; try { p = fs.realpathSync(c); } catch (e) { continue; }
    const m = p.match(/^(.*\/)chromium-(\d+)\/chrome-linux(?:64)?\/chrome$/), t = p.match(/^(.*\/)chrome-linux64\/chrome$/);
    const s = m ? `${m[1]}chromium_headless_shell-${m[2]}/${shell}` : t ? t[1] + shell : null;
    if (s && fs.existsSync(s)) return s;
  }
  return null;
}
const playwrightChromium = () => { try { return load('playwright', 'css-physics').chromium.executablePath(); } catch (e) { return ''; } };

// file path (resolved against the cwd) -> file:// URL
const fileUrl = f => url.pathToFileURL(path.resolve(f)).href;

// space-separated extra flags from an environment variable (the tools' ARGS / FLAGS)
const envArgs = name => (process.env[name] ? process.env[name].split(' ') : []);

function profile(name) {
  const P = PROFILES[name];
  if (!P) throw new Error(`unknown browser profile ${name} (${Object.keys(PROFILES).join(', ')})`);
  let chromium;
  const pw = () => (chromium = chromium || load(P.pkg, P.home).chromium);
  // go(opts + the profile's executable and flags); without CHROME, the image's Chromium if Playwright's is missing
  const start = async (opts, go) => {
    const { args, extraArgs = [], ...rest } = opts;
    const o = { ...rest, executablePath: await P.executablePath(), args: [...(args || P.args), ...extraArgs] };
    try {
      return await go(o);
    } catch (e) {
      if (o.executablePath || !/Executable doesn't exist/.test(e.message) || !fs.existsSync(IMAGE_CHROME)) throw e;
      console.error(`browser.js: Playwright's own Chromium isn't installed; using ${IMAGE_CHROME} (set CHROME to choose)`);
      return go({ ...o, executablePath: IMAGE_CHROME });
    }
  };
  return {
    name,
    args: P.args,
    executablePath: P.executablePath,
    shell: headlessShell,
    get chromium() { return pw(); },
    launch: (opts = {}) => start(opts, o => pw().launch(o)),
    // a browser on a profile directory (paint's tools: dictionaries persist across restarts); headless by default
    launchPersistentContext: (dir, opts = {}) =>
      start({ headless: true, ...opts }, o => pw().launchPersistentContext(dir, o)),
    async open(browser, file, pageOpts = {}, gotoOpts) {
      const p = await browser.newPage(pageOpts);
      await p.goto(fileUrl(file), gotoOpts);
      return p;
    },
  };
}

module.exports = { profile, fileUrl, envArgs, PROFILES, IMAGE_CHROME, imageBrowser };
