// labqr.js — a QR code of a URL, for the device lab (labserver.js prints it, labpage.html draws it): typing a random token on a
// phone is no fun. Byte mode, error correction L, versions 1 to 6 (134 characters): one alignment pattern, no version field.
//   qr('http://…') -> rows of booleans, true = dark;  text(url) -> half blocks for a terminal;  qrSvg(url) -> an <svg>
const [qr, text, qrSvg] = (() => {
  // per version: data codewords per block, error correction codewords per block, blocks
  const V = [, [19, 7, 1], [34, 10, 1], [55, 15, 1], [80, 20, 1], [108, 26, 1], [68, 18, 2]];
  const EXP = [], LOG = []; for (let i = 0, x = 1; i < 255; i++) { EXP[i] = EXP[i + 255] = x; LOG[x] = i; x <<= 1; if (x > 255) x ^= 285; }
  const mul = (a, b) => a && b ? EXP[LOG[a] + LOG[b]] : 0;
  // the remainder of the block's polynomial: its Reed-Solomon codewords
  const ecc = (data, n) => { let g = [1]; for (let i = 0; i < n; i++) g = [...g, 0].map((c, j) => c ^ (j ? mul(g[j - 1], EXP[i]) : 0));
    const r = [...data, ...Array(n).fill(0)]; for (let i = 0; i < data.length; i++) { const c = r[i]; if (c) g.forEach((k, j) => { r[i + j] ^= mul(k, c); }); } return r.slice(-n); };
  const MASK = [(y, x) => (y + x) % 2, y => y % 2, (y, x) => x % 3, (y, x) => (y + x) % 3, (y, x) => ((y >> 1) + Math.floor(x / 3)) % 2, (y, x) => y * x % 2 + y * x % 3,
    (y, x) => (y * x % 2 + y * x % 3) % 2, (y, x) => ((y + x) % 2 + y * x % 3) % 2];
  const penalty = m => { const N = m.length; let p = 0, dark = 0;
    for (const at of [(i, j) => m[i][j], (i, j) => m[j][i]]) for (let i = 0; i < N; i++) { let run = 1, s = ''; for (let j = 0; j < N; j++) { s += at(i, j) ? 1 : 0; if (j && at(i, j) === at(i, j - 1)) run++; else run = 1; if (run === 5) p += 3; else if (run > 5) p++; }
      for (let k = -1; (k = s.indexOf('1011101', k + 1)) >= 0;) if (/0000$/.test('0000' + s.slice(0, k)) || /^0000/.test(s.slice(k + 7) + '0000')) p += 40; }
    for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) { dark += m[i][j]; if (i && j && m[i][j] === m[i - 1][j] && m[i][j] === m[i][j - 1] && m[i][j] === m[i - 1][j - 1]) p += 3; }
    return p + 10 * Math.floor(Math.abs(dark * 20 / (N * N) - 10)); };
  const qr = s => {
    const bytes = [...new TextEncoder().encode(s)], v = V.findIndex(q => q && q[0] * q[2] >= bytes.length + 2); if (v < 0) throw new Error(`too long for a QR code here: ${s}`);
    const [k, e, blocks] = V[v], N = 17 + 4 * v;
    // mode 0100, the length, the bytes, a terminator, then the two padding bytes in turn; each block its own codewords, interleaved
    const bits = '0100' + [bytes.length, ...bytes].map(b => b.toString(2).padStart(8, '0')).join('') + '0000', data = bits.match(/.{8}/g).map(b => parseInt(b, 2));
    for (let i = 0; data.length < k * blocks; i++) data.push(i % 2 ? 17 : 236);
    const D = Array.from({ length: blocks }, (_, b) => data.slice(b * k, (b + 1) * k)), E = D.map(d => ecc(d, e)), out = [];
    for (let i = 0; i < k; i++) for (const d of D) out.push(d[i]); for (let i = 0; i < e; i++) for (const x of E) out.push(x[i]);
    // the fixed patterns (true or false), what's left is undefined: three finders, their margins, the timing lines, the alignment square, the format's place
    const m = Array.from({ length: N }, () => Array(N)), set = (y, x, on) => { if (y >= 0 && x >= 0 && y < N && x < N) m[y][x] = !!on; };
    for (const [y, x] of [[3, 3], [3, N - 4], [N - 4, 3]]) for (let i = -4; i <= 4; i++) for (let j = -4; j <= 4; j++) { const d = Math.max(Math.abs(i), Math.abs(j)); set(y + i, x + j, d !== 2 && d !== 4); }
    if (v > 1) for (let i = -2; i <= 2; i++) for (let j = -2; j <= 2; j++) set(N - 7 + i, N - 7 + j, Math.max(Math.abs(i), Math.abs(j)) !== 1);
    for (let i = 8; i < N - 8; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
    const format = (g, mask) => { let r = 8 | mask, c = r << 10; for (let i = 4; i >= 0; i--) if (c >> (i + 10) & 1) c ^= 1335 << i; r = (r << 10 | c) ^ 21522;     // (01: level L)
      for (let i = 0; i < 15; i++) { const b = !!(r >> i & 1); g[i < 6 ? i : i < 8 ? i + 1 : N - 15 + i][8] = b; g[8][i < 8 ? N - 1 - i : i < 9 ? 7 : 14 - i] = b; } g[N - 8][8] = true; };
    format(m, 0);
    const holes = []; for (let x = N - 1, up = true; x > 0; x -= 2, up = !up) { if (x === 6) x--; for (let i = 0; i < N; i++) for (const c of [x, x - 1]) { const y = up ? N - 1 - i : i; if (m[y][c] === undefined) holes.push([y, c]); } }
    const all = MASK.map((f, mask) => { const g = m.map(r => [...r]); holes.forEach(([y, x], i) => { g[y][x] = !!((out[i >> 3] >> (7 - i % 8) & 1) ^ (f(y, x) === 0)); }); format(g, mask); return g; });
    return all.reduce((a, b) => penalty(b) < penalty(a) ? b : a);
  };
  // (dark on light whatever the terminal's colours, with the margin a camera wants)
  const text = s => { const m = qr(s), N = m.length, at = (y, x) => !!(m[y] && m[y][x]), rows = [];
    for (let y = -2; y < N + 2; y += 2) { let r = ''; for (let x = -2; x < N + 2; x++) r += [' ', '▄', '▀', '█'][at(y, x) * 2 + at(y + 1, x)]; rows.push(`    \x1b[30;107m${r}\x1b[0m`); } return rows.join('\n'); };
  const qrSvg = s => { const m = qr(s), N = m.length; return `<svg viewBox="-4 -4 ${N + 8} ${N + 8}" shape-rendering="crispEdges" role="img" aria-label="QR code"><path d="${m.flatMap((r, y) => r.map((on, x) => on ? `M${x} ${y}h1v1h-1z` : '')).join('')}"/></svg>`; };
  return [qr, text, qrSvg];
})();
if (typeof module !== 'undefined') module.exports = { qr, text, qrSvg };
