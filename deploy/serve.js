// serve.js <site> [port=8780]: an assembled site (assemble.sh) on http://localhost:<port>, answered as Cloudflare answers it: _headers and
// _redirects, /name for name.html, and text compressed on the way out (zstd 3, Brotli 4 or gzip, by Accept-Encoding) unless _headers names a
// coding. loadtime.js times pages on it over HTTP/2 ({ h2: true }: a throwaway certificate, `spki` for Chromium to accept it by).
// Checked against `wrangler dev` and production's headers on 2026-12-23; the parts of Cloudflare a page can't see are left out.
const fs = require('fs'), path = require('path'), os = require('os'), z = require('zlib'), crypto = require('crypto'), C = z.constants;
const TYPES = { '.html': 'text/html', '.xhtml': 'application/xhtml+xml', '.css': 'text/css', '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.opus': 'audio/ogg' };
const TEXT = /^(text\/|application\/xhtml|image\/svg)/;
const EDGE = { zstd: b => z.zstdCompressSync(b, { params: { [C.ZSTD_c_compressionLevel]: 3 } }), br: b => z.brotliCompressSync(b, { params: { [C.BROTLI_PARAM_QUALITY]: 4 } }), gzip: b => z.gzipSync(b) };
const pattern = p => new RegExp('^' + p.replace(/[.+^${}()|[\]\\?]/g, '\\$&').replace(/\*/g, '(?<splat>.*)').replace(/:([A-Za-z]\w*)/g, '(?<$1>[^/]+)') + '$');
const fill = (text, names) => Object.entries(names || {}).reduce((t, [k, v]) => t.split(':' + k).join(v), text);

function load(site) {
  const lines = f => fs.existsSync(path.join(site, f)) ? fs.readFileSync(path.join(site, f), 'utf8').split('\n').filter(l => l.trim() && l.trim()[0] !== '#') : [];
  const rules = [], made = new Map();
  for (const l of lines('_headers')) if (/^\S/.test(l)) rules.push({ at: pattern(l.trim()), set: [] }); else { const i = l.indexOf(':'); rules.at(-1).set.push([l.slice(0, i).trim().toLowerCase(), l.slice(i + 1).trim()]); }
  const redirects = lines('_redirects').map(l => l.trim().split(/\s+/)).map(([from, to, code]) => ({ at: pattern(from), to, code: +code || 302 }));
  return (url, accept = '') => {                       // -> [status, headers, body]
    let p = decodeURIComponent(url.split('?')[0]); const asked = p;
    for (const r of redirects) { const m = r.at.exec(p); if (m && r.code !== 200) return [r.code, { location: fill(r.to, m.groups) }]; if (m) { p = fill(r.to, m.groups); break; } }
    let f = path.join(site, p.endsWith('/') ? p + 'index.html' : p); if (!fs.existsSync(f)) f += '.html';
    if (!f.startsWith(path.resolve(site)) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return [404, {}];
    const h = { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream', 'cache-control': 'public, max-age=0, must-revalidate' };
    for (const r of rules) { const m = r.at.exec(asked); if (m) for (const [k, v] of r.set) h[k] = fill(v, m.groups); }
    if (['br', 'gzip'].includes(h['content-encoding'])) throw new Error(`${asked}: the asset Worker would compress a body marked ${h['content-encoding']} again`);
    const coding = h['content-encoding'] || !TEXT.test(h['content-type']) ? '' : Object.keys(EDGE).find(k => accept.split(/[ ,]+/).includes(k)) || '', key = coding + ' ' + f;
    if (!made.has(key)) { const b = fs.readFileSync(f); made.set(key, [coding ? EDGE[coding](b) : b, `"${crypto.createHash('md5').update(b).digest('hex')}"`]); }
    const [body, etag] = made.get(key);
    return [200, coding ? { ...h, etag: 'W/' + etag, 'content-encoding': coding } : { ...h, etag, 'content-length': body.length }, body];
  };
}

function certificate() {
  const d = fs.mkdtempSync(path.join(os.tmpdir(), 'serve-'));
  try {
    require('child_process').execFileSync('openssl', ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '2', '-subj', '/CN=localhost',
      '-addext', 'subjectAltName=DNS:localhost', '-keyout', d + '/key', '-out', d + '/cert'], { stdio: 'ignore' });
    return { key: fs.readFileSync(d + '/key'), cert: fs.readFileSync(d + '/cert') };
  } finally { fs.rmSync(d, { recursive: true }); }
}

async function serve(site, { port = 0, h2 = false } = {}) {
  const answer = load(path.resolve(site)), tls = h2 && certificate();
  const on = (q, r) => { const [status, h, body] = answer(q.url, q.headers['accept-encoding']); r.writeHead(status, h); r.end(q.method === 'HEAD' ? undefined : body); };
  const srv = h2 ? require('http2').createSecureServer({ ...tls, allowHTTP1: true }, on) : require('http').createServer(on), open = new Set();
  srv.on(h2 ? 'secureConnection' : 'connection', s => { open.add(s); s.on('close', () => open.delete(s)).on('error', () => {}); });
  await new Promise((ok, no) => srv.once('error', no).listen(port, '127.0.0.1', ok));
  return { url: `http${h2 ? 's' : ''}://localhost:${srv.address().port}`, answer, close: () => new Promise(ok => { srv.close(ok); for (const s of open) s.destroy(); }),
    spki: h2 && crypto.createHash('sha256').update(new crypto.X509Certificate(tls.cert).publicKey.export({ type: 'spki', format: 'der' })).digest('base64') };
}
module.exports = { serve };
if (require.main === module) serve(process.argv[2], { port: +process.argv[3] || 8780 }).then(s => console.log(`${process.argv[2]} on ${s.url}/`));
