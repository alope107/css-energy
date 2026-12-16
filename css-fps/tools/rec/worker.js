// worker.js: the recorder's encoder (rec.js). Takes captured frames (a VideoFrame stream from MediaStreamTrackProcessor,
// or ImageBitmaps posted one at a time), crops them to the game's frame, scales them, encodes each as JPEG and keeps
// the last `keep` ms. 'snap' returns the kept frames; 'sheets' draws contact sheets of them. Times are absolute ms
// (performance.timeOrigin + now), as rec.js's state samples are.
let ring = [], keep = 5000, crop = null, scale = 1, maxW = 2560, busy = false, count = 0, drops = 0, reads = 0, encMs = 0;
const canvas = new OffscreenCanvas(16, 16), ctx = canvas.getContext('2d');
const now = () => performance.timeOrigin + performance.now();

async function encode(src, w, h, t) {
  const c = crop || { x: 0, y: 0, w: 1, h: 1 };
  const sx = Math.round(c.x * w), sy = Math.round(c.y * h), sw = Math.round(c.w * w), sh = Math.round(c.h * h);
  let ow = Math.round(sw * scale), oh = Math.round(sh * scale);
  if (ow > maxW) { oh = Math.round(oh * maxW / ow); ow = maxW; }
  if (canvas.width !== ow || canvas.height !== oh) { canvas.width = ow; canvas.height = oh; }
  ctx.drawImage(src, sx, sy, sw, sh, 0, 0, ow, oh);
  const e0 = performance.now();
  const blob = await canvas.convertToBlob({ type: 'image/jpeg', quality: 0.92 });
  encMs += performance.now() - e0;
  ring.push({ t, blob }); count++;
  while (ring.length && ring[0].t < t - keep) ring.shift();
}

// (a new stream replaces the one before: rec.js restarts the feed when a capture's first frame doesn't come)
let reader = null;
async function pump(readable) {
  if (reader) reader.cancel().catch(() => {});
  const rd = reader = readable.getReader(); let first = true;
  for (;;) {
    const { value: fr, done } = await rd.read();
    if (done || rd !== reader) { if (fr) fr.close(); break; }
    const t = now(); reads++;
    if (first) { first = false; postMessage({ first: true }); postMessage({ dbg: 'first frame ' + fr.displayWidth + 'x' + fr.displayHeight + ' crop ' + JSON.stringify(crop) + ' scale ' + scale }); }
    try { await encode(fr, fr.displayWidth, fr.displayHeight, t); } finally { fr.close(); }
  }
}

async function sheets(frames, t0) {
  const COLS = 6, ROWS = 8, TW = 320, out = [];
  for (let s = 0; s < frames.length; s += COLS * ROWS) {
    const part = frames.slice(s, s + COLS * ROWS);
    const b0 = await createImageBitmap(part[0].blob), TH = Math.round(TW * b0.height / b0.width); b0.close();
    const rows = Math.ceil(part.length / COLS), cv = new OffscreenCanvas(COLS * TW, rows * (TH + 16)), g = cv.getContext('2d');
    g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height); g.font = '12px sans-serif';
    for (let i = 0; i < part.length; i++) {
      const b = await createImageBitmap(part[i].blob), x = (i % COLS) * TW, y = Math.floor(i / COLS) * (TH + 16);
      g.drawImage(b, x, y + 16, TW - 2, TH); b.close();
      g.fillStyle = '#ff0'; g.fillText(`f${String(s + i + 1).padStart(4, '0')}  ${Math.round(part[i].t - t0)} ms`, x + 3, y + 12);
    }
    out.push(await cv.convertToBlob({ type: 'image/jpeg', quality: 0.85 }));
  }
  return out;
}

onmessage = async ({ data: m }) => {
  if (m.cfg) ({ keep, crop, scale, maxW } = { keep, crop, scale, maxW, ...m.cfg });
  if (m.readable) pump(m.readable).catch(e => postMessage({ error: String(e) }));
  if (m.bitmap) {                       // (the fallback: one ImageBitmap at a time; dropped while one is encoding)
    if (busy) { m.bitmap.close(); drops++; return; }
    busy = true;
    try { await encode(m.bitmap, m.bitmap.width, m.bitmap.height, m.t); } finally { m.bitmap.close(); busy = false; }
  }
  if (m.cmd === 'snap') postMessage({ snap: ring.slice(), id: m.id });
  if (m.cmd === 'sheets') postMessage({ sheets: await sheets(m.frames, m.t0), id: m.id });
  if (m.cmd === 'reset') ring = [];
};
let last = 0, lastReads = 0, lastEnc = 0;
setInterval(() => {
  const n = count - last;
  postMessage({ stats: { fps: n, got: reads - lastReads, enc: n ? (encMs - lastEnc) / n : 0, kept: ring.length, span: ring.length ? ring[ring.length - 1].t - ring[0].t : 0, drops } });
  last = count; lastReads = reads; lastEnc = encMs;
}, 1000);
