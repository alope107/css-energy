// server.js [port]: the frame recorder's server (harness only; `make rec` in css-fps/). Serves the repo read-only, as
// the 8765 server does, plus:
//   PUT  /rec/save/<capture>/<file>   writes css-fps/captures/<capture>/<file> (the recorder's frames, state, notes)
//   GET  /rec/cap/<capture>/<file>    reads it back (the viewer)
//   GET  /rec/list                    the captures, newest first: [{name, frames, marks, note}]
//   GET  /rec/pages                   the built pages to play: css-fps/out/*.html
// Open http://localhost:<port>/ (the recorder, tools/rec/rec.html); the frames viewer is tools/rec/view.html.
// CAPTURES=dir writes the captures elsewhere (tools/rec/test.js). Same origin as the game page, so the recorder can read the engine's registers out of its frame.
const http = require('http'), fs = require('fs'), path = require('path');
const { TYPES } = require('../../../shared/js/serve.js');
const ROOT = path.resolve(__dirname, '../../..'), CAP = path.resolve(process.env.CAPTURES || path.join(__dirname, '../../captures'));
const PORT = +(process.argv[2] || process.env.PORT || 8767);
const NAME = /^\w[\w.-]*$/;      // a capture or a file in it (not `..`: css-fps/ itself)
const send = (r, code, body, type = 'application/json') => { r.writeHead(code, {'Content-Type': type, 'Cache-Control': 'no-store'}); r.end(body); };

function list() {
  if (!fs.existsSync(CAP)) return [];
  return fs.readdirSync(CAP).filter(n => fs.existsSync(path.join(CAP, n, 'frames.json'))).sort().reverse().map(name => {
    const d = path.join(CAP, name), fr = JSON.parse(fs.readFileSync(path.join(d, 'frames.json'), 'utf8'));
    let notes = null; try { notes = JSON.parse(fs.readFileSync(path.join(d, 'notes.json'), 'utf8')); } catch {}
    return { name, frames: fr.frames.length, page: fr.page, marks: notes ? notes.marks.length : 0, note: notes ? notes.note : '' };
  });
}

function handle(q, r) {
  const url = decodeURIComponent(q.url.split('?')[0]);
  if (q.method === 'PUT' && url.startsWith('/rec/save/')) {
    const [name, file] = url.slice(10).split('/');
    if (!NAME.test(name || '') || !NAME.test(file || '')) return send(r, 400, '"bad name"');
    const chunks = [];
    q.on('data', c => chunks.push(c));
    q.on('end', () => {
      fs.mkdirSync(path.join(CAP, name), { recursive: true });
      fs.writeFileSync(path.join(CAP, name, file), Buffer.concat(chunks));
      send(r, 200, '"ok"');
    });
    return;
  }
  if (url.startsWith('/rec/cap/')) {
    const [name, file] = url.slice(9).split('/'), f = path.join(CAP, name || '', file || '');
    if (!NAME.test(name || '') || !NAME.test(file || '') || !fs.existsSync(f)) return send(r, 404, 'not found', 'text/plain');
    // (frames never change once written: cached, so the viewer's preload makes stepping instant; the JSON can)
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream', 'Cache-Control': f.endsWith('.jpg') ? 'max-age=86400' : 'no-store' });
    return fs.createReadStream(f).pipe(r);
  }
  if (url === '/rec/list') return send(r, 200, JSON.stringify(list()));
  if (url === '/rec/pages') {
    const out = path.join(ROOT, 'css-fps/out');
    const pages = fs.existsSync(out) ? fs.readdirSync(out).filter(f => f.endsWith('.html')).sort().map(f => 'css-fps/out/' + f) : [];
    return send(r, 200, JSON.stringify(pages));
  }
  if (url === '/') { r.writeHead(302, { Location: '/css-fps/tools/rec/rec.html' }); return r.end(); }
  const f = path.join(ROOT, url);
  if (!f.startsWith(ROOT + path.sep) || !fs.existsSync(f) || !fs.statSync(f).isFile()) return send(r, 404, 'not found', 'text/plain');
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream', 'Cache-Control': 'no-store' });
  fs.createReadStream(f).pipe(r);
}

// (a request it can't read, /% say, gets a 400: it used to end the server)
http.createServer((q, r) => { try { handle(q, r); } catch (e) { if (!r.headersSent) send(r, 400, '"bad request"'); } }).listen(PORT, '127.0.0.1', () => console.log(`recorder: http://localhost:${PORT}/  (captures in ${path.relative(process.cwd(), CAP) || '.'})`));
