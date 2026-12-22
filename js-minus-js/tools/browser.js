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
Object.assign(exports, { launch: FF ? launchFF : B.launch, open: B.open, fileUrl, envArgs, FF });
