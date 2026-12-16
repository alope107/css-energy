// run.js — the polyfills' checks, in Chromium, Firefox and WebKit (harness only: the pages and polyfills never run script).
//
//   node test/run.js                       every case, every engine
//   node test/run.js sibling inherit       cases whose name contains one of the words
//   ENGINES=firefox node test/run.js       one engine (comma list: chromium,firefox,webkit)
//   NATIVE=1 node test/run.js              keep the polyfills' native fast paths (default: strip them, so the
//                                          fallback is what runs even where the engine has the feature)
//
// A case is test/cases/<name>.js: { page: 'pages/<name>.html', viewport?, async check(t) }. The page links the
// polyfills from /src/. Requests go to http://pf.test/, served from this folder; a stylesheet under /src/ loses every
// region between `/* native */` and `/* /native */`, so a case sees the fallback alone. A page that needs the native
// feature for its oracle uses it inline, outside /src/.
//
// A fallback guarded by `@supports not (…) /* fallback */ {` (skipped where the feature is native) is unguarded.
//
// t.ok(name, cond, detail)      one verdict line (shared/js/verdict.js format), prefixed with the engine
// t.page                          the Playwright page
// t.eval(fn, arg)                 page.evaluate
// t.has(prop, value)              CSS.supports in this engine
// t.shot(selector)                PNG of an element: {width, height, data} (DUMP=dir also writes it there)
// t.diff(a, b, tol, edge)         fraction of pixels whose channels differ by more than tol (default 24); edge: skip
//                                 pixels next to a near-white background (antialiased edges)
// t.engine                        'chromium' | 'firefox' | 'webkit'
// t.skip(name, why)               a SKIP line (not counted): the engine lacks something the fallback needs
const fs = require('fs'), path = require('path');
const ROOT = path.join(__dirname, '..');
const V = require(path.join(ROOT, '..', 'shared', 'js', 'verdict.js'))();
const { PNG } = require(path.join(ROOT, 'node_modules', 'pngjs'));

function loadPlaywright() {
  const tries = [path.join(ROOT, 'node_modules', 'playwright'), path.join(ROOT, '..', 'css-physics', 'node_modules', 'playwright'),
    '/opt/node22/lib/node_modules/playwright', 'playwright'];
  for (const t of tries) { try { return require(t); } catch (e) { /* next */ } }
  throw new Error('no playwright: run `make setup` at the repo root');
}
const pw = loadPlaywright();

const MIME = { '.html': 'text/html', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2',
  '.ttf': 'font/ttf', '.otf': 'font/otf', '.js': 'text/javascript' };
// The fallback of a polyfill that skips its rules where the feature is native is `@supports not (…) /* fallback */ {`:
// stripping turns that guard into one that always holds.
const stripNative = css => css.replace(/\/\* native \*\/[\s\S]*?\/\* \/native \*\//g, '')
  .replace(/@supports not [^{]*?\/\* fallback \*\/\s*\{/g, '@supports (display: block) {');

async function route(page) {
  await page.route('http://pf.test/**', async r => {
    const u = new URL(r.request().url());
    const f = path.join(ROOT, decodeURIComponent(u.pathname));
    if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return r.fulfill({ status: 404, body: 'nope' });
    let body = fs.readFileSync(f);
    const ext = path.extname(f);
    if (ext === '.css' && u.pathname.startsWith('/src/') && !process.env.NATIVE && !u.searchParams.has('native')) body = stripNative(body.toString());
    return r.fulfill({ status: 200, contentType: MIME[ext] || 'application/octet-stream', body });
  });
}

function decode(buf) { return PNG.sync.read(buf); }
// edge = true: skip pixels next to the page background in either image (antialiased shape edges differ by engine
// and by clip method; the inside must not)
function diff(a, b, tol = 24, edge = false) {
  if (a.width !== b.width || a.height !== b.height) return 1;
  let bad = 0;
  const bgAt = (img, x, y) => { const o = (y * img.width + x) * 4; return img.data[o] > 245 && img.data[o + 1] > 245 && img.data[o + 2] > 245; };
  const nearBg = i => { const p = i / 4, x = p % a.width, y = (p - x) / a.width;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const X = x + dx, Y = y + dy; if (X < 0 || Y < 0 || X >= a.width || Y >= a.height) continue;
      if (bgAt(a, X, Y) || bgAt(b, X, Y)) return true; }
    return false; };
  for (let i = 0; i < a.data.length; i += 4) {
    if (edge && nearBg(i)) continue;
    if (Math.abs(a.data[i] - b.data[i]) > tol || Math.abs(a.data[i + 1] - b.data[i + 1]) > tol ||
        Math.abs(a.data[i + 2] - b.data[i + 2]) > tol || Math.abs(a.data[i + 3] - b.data[i + 3]) > tol) bad++;
  }
  return bad / (a.width * a.height);
}

// --disable-lcd-text: grayscale text antialiasing. Where fontconfig asks for subpixel rendering (rgba: rgb, as in
// this devcontainer) Chromium tints glyph edges per channel: black text gets orange fringes and a red glyph's stem
// turns rgb(221, 7, 47), so pixel checks that look for a colour depend on the machine's font settings.
const CHROMIUM_ARGS = ['--no-sandbox', '--disable-lcd-text'];
async function launch(kind) {
  if (kind === 'chromium' && process.env.CHROME) return pw.chromium.launch({ executablePath: process.env.CHROME, args: CHROMIUM_ARGS });
  return pw[kind].launch(kind === 'chromium' ? { args: CHROMIUM_ARGS } : {});
}

async function main() {
  const words = process.argv.slice(2);
  const engines = (process.env.ENGINES || 'chromium,firefox,webkit').split(',');
  const cases = fs.readdirSync(path.join(__dirname, 'cases')).filter(f => f.endsWith('.js')).map(f => f.slice(0, -3)).sort()
    .filter(n => !words.length || words.some(w => n.includes(w)));
  let skipped = 0;
  for (const engine of engines) {
    let browser;
    try { browser = await launch(engine); } catch (e) { console.log(`SKIP ${engine}: ${e.message.split('\n')[0]}`); continue; }
    for (const name of cases) {
      const c = require(path.join(__dirname, 'cases', name + '.js'));
      if (c.engines && !c.engines.includes(engine)) { console.log(`SKIP ${engine}/${name}: not for this engine`); skipped++; continue; }
      const ctx = await browser.newContext({ viewport: c.viewport || { width: 800, height: 600 }, colorScheme: c.colorScheme || 'light' });
      const page = await ctx.newPage();
      await route(page);
      const t = {
        engine, page,
        ok: (n, cond, detail) => V.ok(`${engine}/${name}/${n}`, cond, detail),
        skip: (n, why) => { skipped++; console.log(`SKIP ${engine}/${name}/${n}: ${why}`); },
        eval: (fn, arg) => page.evaluate(fn, arg),
        has: (p, v) => page.evaluate(([p, v]) => CSS.supports(p, v), [p, v]),
        shot: async sel => {
          const buf = await page.locator(sel).screenshot({ animations: 'disabled' });
          if (process.env.DUMP) { fs.mkdirSync(process.env.DUMP, { recursive: true }); fs.writeFileSync(path.join(process.env.DUMP, `${engine}-${name}-${sel.replace(/\W/g, '')}.png`), buf); }
          return decode(buf);
        },
        diff,
      };
      try {
        await page.goto(`http://pf.test/test/${c.page}`);
        await page.evaluate(() => document.fonts.ready);
        await c.check(t);
      } catch (e) { V.ok(`${engine}/${name}/harness`, false, e.message.split('\n')[0]); }
      await ctx.close();
    }
    await browser.close();
  }
  if (skipped) console.log(`(${skipped} skipped)`);
}
main().then(V.done, V.crash);
