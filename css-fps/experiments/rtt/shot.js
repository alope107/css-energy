// node shot.js page.html out.png [chromium|firefox] [gpu]
const path = require('path');
const pw = require(require.resolve('playwright', { paths: [path.join(__dirname, '../../../css-physics')] }));
(async () => {
  const [page, out, kind = 'chromium', gpu] = process.argv.slice(2);
  const opts = kind === 'chromium' ? { args: ['--no-sandbox', ...(gpu ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--disable-gpu'])], executablePath: process.env.CHROME } : {};
  if (kind === 'firefox') opts.executablePath = '/ms-playwright/firefox-1555/firefox/firefox';
  const b = await pw[kind].launch(opts);
  const p = await b.newPage({ viewport: { width: +(process.env.W||1300), height: +(process.env.H||800) } });
  await p.goto('file://' + path.resolve(page)); await p.waitForTimeout(800);
  await p.screenshot({ path: out }); console.log(b.version()); await b.close();
})();
