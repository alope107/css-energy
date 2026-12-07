// serve.js — a local HTTP server on a free port for a harness (harness only).
//   const S = await serve({dir: 'out'});           // files under dir (404 outside it), a content type by extension
//   const S = await serve({handler: (q, r) => …});  // or any request handler
//   await page.goto(S.url + 'riftlab.html'); …; await S.close();
// (paint's tools use paint/serve.js: its pages need response headers this doesn't send.)
const http = require('http'), fs = require('fs'), path = require('path');
const TYPES = { '.html': 'text/html; charset=utf-8', '.xhtml': 'application/xhtml+xml', '.css': 'text/css', '.js': 'text/javascript',
  '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.ogg': 'audio/ogg',
  '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.woff2': 'font/woff2' };

function files(dir) {
  dir = path.resolve(dir);
  return (q, r) => {
    const f = path.join(dir, decodeURIComponent(q.url.split('?')[0]));
    if (!f.startsWith(dir + path.sep) || !fs.existsSync(f) || !fs.statSync(f).isFile()) { r.writeHead(404); return r.end(); }
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
    fs.createReadStream(f).pipe(r);
  };
}

async function serve({ dir, handler, host = '127.0.0.1' } = {}) {
  const srv = http.createServer(handler || files(dir));
  await new Promise((ok, bad) => { srv.once('error', bad); srv.listen(0, host, ok); });
  const port = srv.address().port;
  return { srv, port, url: `http://${host}:${port}/`, close: () => new Promise(ok => srv.close(() => ok())) };
}

module.exports = { serve, TYPES };
