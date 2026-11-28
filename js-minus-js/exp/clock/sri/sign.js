// sign.js — ed25519 SRI message signatures (RFC 9421, Chrome's signature-based SRI profile) for a list of expiry
// times. Reads {"expires": [unix seconds, ...]} on stdin, writes {"pub", "digest", "sigs": [...]} and the probe
// image to argv[2]. The key is key.pem beside this file (made on first use; it guards nothing: anyone may sign a
// clock threshold, they only fool their own page).
//   echo '{"expires":[1795889556]}' | node exp/clock/sri/sign.js site/p.png
const crypto = require('crypto'), fs = require('fs'), path = require('path'), zlib = require('zlib');
const KEY = path.join(__dirname, 'key.pem');

function png(w, h, text) {
  const table = [...Array(256)].map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc = b => { let c = 0xFFFFFFFF; for (const x of b) c = table[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  const chunk = (ty, d) => { const l = Buffer.alloc(4), c = Buffer.alloc(4), td = Buffer.concat([Buffer.from(ty), d]);
    l.writeUInt32BE(d.length); c.writeUInt32BE(crc(td)); return Buffer.concat([l, td, c]); };
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 2;
  const raw = Buffer.concat([...Array(h)].map(() => Buffer.concat([Buffer.from([0]), Buffer.alloc(3 * w)])));
  return Buffer.concat([Buffer.from('\x89PNG\r\n\x1a\n', 'binary'), chunk('IHDR', ihdr), ...(text ? [chunk('tEXt', Buffer.from(text))] : []),
    chunk('IDAT', zlib.deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0))]);
}

if (!fs.existsSync(KEY)) fs.writeFileSync(KEY, crypto.generateKeyPairSync('ed25519').privateKey.export({ format: 'pem', type: 'pkcs8' }));
const priv = crypto.createPrivateKey(fs.readFileSync(KEY));
const pub = crypto.createPublicKey(priv).export({ format: 'der', type: 'spki' }).subarray(-32).toString('base64');
// The digest goes in _headers verbatim, after a ':'. Cloudflare reads ':<letter>…' in a header value as a placeholder, so
// pick image bytes whose base64 digest starts with a digit (a text chunk as the nonce).
const b64 = b => crypto.createHash('sha256').update(b).digest('base64');
let body, k = 0;
do body = png(1, 1, `n\0${k++}`); while (!/^[0-9]/.test(b64(body)));
const digest = `sha-256=:${b64(body)}:`;
const params = exp => `("unencoded-digest";sf);keyid="${pub}";tag="ed25519-integrity";expires=${exp}`;
const { expires } = JSON.parse(fs.readFileSync(0, 'utf8'));
const sigs = expires.map(e => crypto.sign(null, Buffer.from(`"unencoded-digest";sf: ${digest}\n"@signature-params": ${params(e)}`), priv).toString('base64'));
fs.writeFileSync(process.argv[2], body);
process.stdout.write(JSON.stringify({ pub, digest, params: params(':exp'), sigs }));
