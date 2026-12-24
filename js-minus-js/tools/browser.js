// browser.js — headless Chromium for the harness scripts (harness only: the pages themselves never run script).
// CHROME=/path/to/chrome overrides; otherwise the npm package @sparticuz/chromium (Linux x64, Chromium 153) is unpacked
// to /tmp and used. The launcher is shared with css-physics: ../../shared/js/browser.js, profile `fontcpu`.
//   const { launch, open, fileUrl, envArgs } = require('../tools/browser.js');
//   const b = await launch();                          // --no-sandbox --no-proxy-server --disable-gpu
//   const b = await launch({ extraArgs: envArgs('FLAGS') });   // … plus the FLAGS environment variable
//   const b = await launch({ args: ['--no-sandbox'] });        // exactly these flags
// Timing harnesses call b.newPage() themselves and start their clock before p.goto(fileUrl(page)), so load time
// excludes opening the tab.
const { profile, fileUrl, envArgs, imageBrowser } = require('../../shared/js/browser.js');
const B = profile('fontcpu');
// BROWSER=firefox: Firefox instead (for the FF=1 pages), FIREFOX=/path or the newest in ~/pw166/browsers (css-fps's install,
// ../../css-fps/docs/ARCHITECTURE.md §7), else the image's. Chromium's flags don't apply to it.
const FF = process.env.BROWSER === 'firefox';
function firefoxPath() {
  if (process.env.FIREFOX) return process.env.FIREFOX;
  const fs = require('fs'), dir = require('path').join(require('os').homedir(), 'pw166', 'browsers');
  const own = fs.existsSync(dir) ? fs.readdirSync(dir).filter(d => /^firefox-\d+$/.test(d)).sort((a, b) => b.split('-')[1] - a.split('-')[1]) : [];
  return own.map(d => `${dir}/${d}/firefox/firefox`).find(f => fs.existsSync(f)) || imageBrowser('firefox');
}
const launchFF = ({ args, extraArgs, ...o } = {}) => require('playwright-core').firefox.launch({ ...o, executablePath: firefoxPath() });
// the page to drive: p, or in Firefox the frame that holds its page if p is the one for both browsers (gen_css.py ONE). The frame fills the
// window, so the mouse and the keyboard stay p's
const FRAME = new Set(['evaluate', 'evaluateHandle', 'click', 'hover', 'focus', 'locator', 'waitForSelector', 'waitForFunction', '$', '$$']);
async function pageIn(p) {
  if (p.context().browser().browserType().name() !== 'firefox' || !await p.evaluate(() => !!document.querySelector('#ff'))) return p;
  let f; for (const t = Date.now(); !f;) {     // (each frame is asked: Playwright gets no address for an <object>'s, and contentFrame() is null for it)
    for (const x of p.frames()) if (await x.evaluate(() => /\/ff\/[^/]*$/.test(location.pathname) && document.readyState === 'complete').catch(() => false)) f = x;
    if (Date.now() - t > 60000) throw new Error('the page for Firefox did not load in its frame'); if (!f) await p.waitForTimeout(20); }
  return new Proxy(p, { get: (t, k) => { const o = FRAME.has(k) ? f : t, v = o[k]; return typeof v === 'function' ? v.bind(o) : v; } });
}
Object.assign(exports, { launchFF, launchChrome: B.launch, pageIn, launch: FF ? launchFF : B.launch, open: B.open, fileUrl, envArgs, FF });
