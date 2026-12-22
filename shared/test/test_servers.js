// node shared/test/test_servers.js — the local servers (paint/serve.js, js-minus-js/net/server.js, css-fps/tools/rec/
// server.js) against requests a browser wouldn't send: each answers with an error and keeps serving, and the recorder
// writes nothing outside its captures. No browser; ~1 s. Prints the failures and `PASS n/n` (verdict.js).
const fs = require('fs'), http = require('http'), net = require('net'), os = require('os'), path = require('path'), { spawn } = require('child_process');
const V = require('../js/verdict.js')({ quiet: true });
const R = path.join(__dirname, '..', '..'), TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'servers-')), CAP = path.join(TMP, 'captures');

const freePort = () => new Promise(ok => { const s = net.createServer().listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => ok(port)); }); });
// the path goes out as written (fetch and new URL would normalise `..`); 0: no answer
const ask = (port, method, p, body) => new Promise(ok => {
  const q = http.request({ host: '127.0.0.1', port, method, path: p, agent: false }, r => { r.resume(); r.on('end', () => ok(r.statusCode)); });
  q.on('error', () => ok(0)); q.end(body);
});

async function server(name, args, good, bad) {
  const port = await freePort();
  const p = spawn(process.execPath, args.map(a => a === 'PORT' ? String(port) : a), { cwd: R, env: { ...process.env, CAPTURES: CAP }, stdio: ['ignore', 'pipe', 'ignore'] });
  await new Promise((ok, no) => { p.stdout.once('data', ok); p.once('exit', c => no(new Error(`${name} exited (${c})`))); });
  for (const [method, url, body] of bad) {
    const got = await ask(port, method, url, body), after = await ask(port, 'GET', good);
    V.ok(`${name} ${method} ${url}`, got >= 400 && got < 500 && after === 200, `${got || 'no answer'}, then ${good} ${after || 'no answer'}`);
  }
  p.kill();
}
const gets = (...urls) => urls.map(u => ['GET', u]);
const OUT = ['/../../../../../../../../etc/passwd', '/..%2f..%2f..%2f..%2f..%2f..%2f..%2f..%2fetc/passwd'];

(async () => {
  await server('paint', ['paint/serve.js', 'paint/site', 'PORT'], '/c/0/w', gets('/%', '/c/0/%zz', ...OUT));
  await server('net', ['js-minus-js/net/server.js', 'js-minus-js/tests/net', 'PORT'], '/hello.txt',
    gets('/%', '/%00', '//', '/r/x?status=9999', '/net/m0.html?n=-3', ...OUT));
  await server('rec', ['css-fps/tools/rec/server.js', 'PORT'], '/rec/list',
    [...gets('/%', '/rec/cap/../Makefile', ...OUT), ['PUT', '/rec/save/../x.txt', 'x'], ['PUT', '/rec/save/%2e%2e/x.txt', 'x'], ['PUT', '/rec/save/a/..', 'x']]);
  V.ok('rec: nothing written outside captures/', !fs.existsSync(path.join(TMP, 'x.txt')));
  fs.rmSync(TMP, { recursive: true });
})().then(V.done, V.crash);
