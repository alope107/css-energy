// fact.js — does Chrome block a response whose SRI message signature (RFC 9421, ed25519) has expired?
// Builds a tiny static site (a probe image and a _headers rule that copies the signature from the path), serves
// it with paint's serve.js, and loads probes whose `expires` is in the past, the future, and passing while open.
//   node exp/clock/sri/fact.js
const crypto = require('crypto'), fs = require('fs'), path = require('path'), zlib = require('zlib'), { spawn } = require('child_process');
const B = require('../../../../shared/js/browser.js').profile('physics');
const SITE = path.join(__dirname, 'factsite'), PORT = 8790 + Math.floor(Math.random() * 100);

function png(w, h) {   // a w x h black PNG
  const crc = b => { let c, t = []; for (let n = 0; n < 256; n++) { c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    c = 0xFFFFFFFF; for (const x of b) c = t[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  const chunk = (ty, d) => { const l = Buffer.alloc(4); l.writeUInt32BE(d.length); const td = Buffer.concat([Buffer.from(ty), d]);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([l, td, c]); };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  const raw = Buffer.concat([...Array(h)].map(() => Buffer.concat([Buffer.from([0]), Buffer.alloc(3 * w)])));
  return Buffer.concat([Buffer.from('\x89PNG\r\n\x1a\n', 'binary'), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

const { publicKey, privateKey } = crypto.generateKeyPairSync('ed25519');
const pub = publicKey.export({ format: 'der', type: 'spki' }).subarray(-32).toString('base64');
const body = png(4, 1), digest = `sha-256=:${crypto.createHash('sha256').update(body).digest('base64')}:`;
const params = exp => `("unencoded-digest";sf);keyid="${pub}";tag="ed25519-integrity";expires=${exp}`;
const sign = exp => crypto.sign(null, Buffer.from(`"unencoded-digest";sf: ${digest}\n"@signature-params": ${params(exp)}`), privateKey).toString('base64');

fs.mkdirSync(SITE, { recursive: true });
fs.writeFileSync(path.join(SITE, 'p.png'), body);
fs.writeFileSync(path.join(SITE, 'index.html'), '<!DOCTYPE html><title>sri fact</title>');
fs.writeFileSync(path.join(SITE, '_redirects'), '/t/:exp/:n/* /p.png 200\n');
fs.writeFileSync(path.join(SITE, '_headers'), `/t/:exp/:n/*
  Unencoded-Digest: ${digest}
  Signature-Input: sig1=${params(':exp')}
  Signature: sig1=::splat:
  Cache-Control: no-store
`);

(async () => {
  const srv = spawn('node', [path.join(__dirname, '../../../../paint/serve.js'), SITE, String(PORT)], { stdio: 'ignore' });
  await new Promise(r => setTimeout(r, 500));
  const b = await B.launch(); const p = await (await b.newContext()).newPage();
  await p.goto(`http://localhost:${PORT}/`);
  const probe = us => p.evaluate(us => Promise.all(us.map(u => new Promise(res => { const i = new Image(); i.onload = () => res(i.naturalWidth); i.onerror = () => res(0); i.src = u; }))), us);
  const now = Math.floor(Date.now() / 1000);
  const url = (exp, n, sig = sign(exp)) => `/t/${exp}/${n}/${sig}`;
  const w = await probe([url(now - 10, 1), url(now + 10, 1), url(now + 10, 2, sign(now + 11)), `/t/${now + 10}/3/none`]);
  console.log(`past: ${w[0]}px  future: ${w[1]}px  future, wrong signature: ${w[2]}px  no signature value: ${w[3]}px  (4 = loaded, 0 = blocked)`);
  const T = now + 4, seq = [];
  for (let k = 0; k < 8; k++) { const [x] = await probe([url(T, 10 + k)]); seq.push(`${(Date.now() / 1000 - T).toFixed(2)}s:${x ? 'ok' : 'blocked'}`); await p.waitForTimeout(800); }
  console.log(`expires=${T}, probes relative to it: ${seq.join('  ')}`);
  // how a loaded, a blocked and a pending probe render, as <object> (1 px fallback) and as <img alt> (pending: a server
  // that never answers)
  const http = require('http'), hang = http.createServer(() => {}).listen(PORT + 1);
  const n2 = Math.floor(Date.now() / 1000), H = `http://localhost:${PORT}`;
  const srcs = [H + url(n2 + 60, 30), H + url(n2 - 60, 31), `http://localhost:${PORT + 1}/x.png`];
  await p.goto(H + '/');
  await p.evaluate(srcs => { document.body.innerHTML = `<style>object,img{display:inline-block;vertical-align:top} i{display:inline-block;width:1px;height:1px} span{display:block}</style>` +
    srcs.map((s, k) => `<span id=o${k}><object type="image/png" data="${s}"><i></i></object></span><span id=g${k}><img src="${s}" alt="x"></span>`).join(''); }, srcs);
  for (const t of [100, 1000]) {
    await p.waitForTimeout(t);
    const w = await p.evaluate(() => ['o', 'g'].map(k => [0, 1, 2].map(i => document.getElementById(k + i).firstElementChild.getBoundingClientRect().width)));
    console.log(`+${t} ms  <object>: loaded ${w[0][0]}, blocked ${w[0][1]}, pending ${w[0][2]}   <img alt>: loaded ${w[1][0]}, blocked ${w[1][1]}, pending ${w[1][2]}`);
  }
  hang.close(); hang.closeAllConnections?.();
  await b.close(); srv.kill(); process.exit(0);
})();
