// reusecost.js [variants]: compositor cost of a second picture of a 3D scene, by how it's made. A synthetic room of
// ~126 layers (20 boxes, 6 faces each, 6 walls) turns under a CSS animation (every frame redraws), 1280x720.
//   one        the scene alone
//   copy       + a portal-like window (ellipse, overflow hidden, perspective) holding a DOM copy, another camera
//   filter     + filter: url(feOffset+feMerge) on the scene: its picture drawn twice (same camera)
//   reflect    + -webkit-box-reflect on the scene (same camera, mirrored)
//   bdoffset   + an ellipse with backdrop-filter: url(feOffset): the screen behind it, shifted (same camera)
//   bdwarp     + the same with feDisplacementMap (a zoom from a data: map image)
// Software compositing (headless, no GPU) unless SWS=1. Interleaved rounds (ROUNDS, default 4), unleased.
// Prints per variant the median frames/s and Display::DrawAndSwap ms per frame.
const path = require('path'), fs = require('fs');
const B = require('../../../shared/js/browser.js').profile('physics');
const T = require('../../../shared/js/trace.js');
const ROUNDS = +(process.env.ROUNDS || 4), MS = +(process.env.MS || 1500);
function rnd(s) { return () => (s = (s * 16807) % 2147483647) / 2147483647; }
function room(seed) {
  const r = rnd(seed); let h = '';
  const face = (w, hh, tf, c) => `<i style="width:${w}px;height:${hh}px;margin:${-hh / 2}px 0 0 ${-w / 2}px;transform:${tf};background:${c}"></i>`;
  // walls of a 1000-cube room
  const W = 1000, wall = ['#556', '#665', '#565', '#655', '#445', '#776'];
  [['translateZ(-500px)'], ['rotateY(180deg) translateZ(-500px)'], ['rotateY(90deg) translateZ(-500px)'], ['rotateY(-90deg) translateZ(-500px)'],
   ['rotateX(90deg) translateZ(-500px)'], ['rotateX(-90deg) translateZ(-500px)']].forEach(([t], i) => h += face(W, W, t, `linear-gradient(45deg,${wall[i]},#222)`));
  for (let b = 0; b < 20; b++) {
    const x = (r() - .5) * 800, y = 300 - r() * 200, z = (r() - .5) * 800, s = 40 + r() * 80, c = `hsl(${r() * 360} 60% 55%)`;
    const t0 = `translate3d(${x}px,${y}px,${z}px) rotateY(${r() * 90}deg)`;
    for (const t of ['', 'rotateY(90deg)', 'rotateY(180deg)', 'rotateY(-90deg)', 'rotateX(90deg)', 'rotateX(-90deg)'])
      h += face(s, s, `${t0} ${t} translateZ(${s / 2}px)`, c);
  }
  return h;
}
const R = room(7);
const css = `body{margin:0;overflow:hidden;background:#000}
.v{position:absolute;inset:0;perspective:600px;overflow:hidden}
.w{position:absolute;left:50%;top:50%;transform-style:preserve-3d;animation:spin 12s linear infinite}
.w i{position:absolute;left:0;top:0;backface-visibility:hidden}
@keyframes spin{from{transform:translateZ(600px) rotateY(0)}to{transform:translateZ(600px) rotateY(360deg)}}
.win{position:absolute;left:740px;top:80px;width:420px;height:560px;border-radius:50%;overflow:hidden;perspective:500px;outline:4px solid #f80}
.win .w{animation-delay:-4s}
.bd{position:absolute;left:740px;top:80px;width:420px;height:560px;border-radius:50%;outline:4px solid #f80}
.reflect{-webkit-box-reflect:right 0}
.filter{filter:url(#dup)}`;
const svg = `<svg width="0" height="0" style="position:absolute"><defs>
<filter id="dup" x="0" y="0" width="1280" height="720" filterUnits="userSpaceOnUse"><feOffset dx="640" result="o"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="o"/></feMerge></filter>
<filter id="off" x="0" y="0" width="420" height="560" filterUnits="userSpaceOnUse"><feOffset dx="-300"/></filter>
<filter id="warp" x="0" y="0" width="420" height="560" filterUnits="userSpaceOnUse">
<feImage href="data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="420" height="560"><defs><linearGradient id="a"><stop offset="0" stop-color="#f00"/><stop offset="1" stop-color="#000"/></linearGradient><linearGradient id="b" x2="0" y2="1"><stop offset="0" stop-color="#0f0"/><stop offset="1" stop-color="#000"/></linearGradient></defs><rect width="420" height="560" fill="url(#a)"/><rect width="420" height="560" fill="url(#b)" style="mix-blend-mode:screen"/></svg>')}" x="0" y="0" width="420" height="560" result="m"/>
<feDisplacementMap in="SourceGraphic" in2="m" scale="300" xChannelSelector="R" yChannelSelector="G"/></filter></defs></svg>`;
const page = {
  one: `<div class="v"><div class="w">${R}</div></div>`,
  copy: `<div class="v"><div class="w">${R}</div></div><div class="win"><div class="w">${R}</div></div>`,
  filter: `<div class="v filter"><div class="w">${R}</div></div>`,
  reflect: `<div class="v reflect" style="width:640px"><div class="w">${R}</div></div>`,
  bdoffset: `<div class="v"><div class="w">${R}</div></div><div class="bd" style="backdrop-filter:url(#off)"></div>`,
  bdwarp: `<div class="v"><div class="w">${R}</div></div><div class="bd" style="backdrop-filter:url(#warp)"></div>`,
};
const dir = path.join(__dirname, 'out'); fs.mkdirSync(dir, {recursive: true});
for (const k in page) fs.writeFileSync(path.join(dir, `reuse-${k}.html`), `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${css}</style></head><body>${svg}${page[k]}</body></html>`);
const med = a => { a = [...a].sort((x, y) => x - y); return a[a.length >> 1]; };
(async () => {
  const vs = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(page);
  const b = await B.launch(process.env.SWS ? {args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']} : {});
  const res = Object.fromEntries(vs.map(v => [v, {fps: [], draw: []}]));
  for (let r = 0; r < ROUNDS; r++) for (const v of vs) {
    const p = await b.newPage({viewport: {width: 1280, height: 720}});
    await p.goto('file://' + path.join(dir, `reuse-${v}.html`)); await p.waitForTimeout(700);
    if (process.env.SHOT && r === 0) await p.screenshot({path: path.join(dir, `reuse-${v}.png`)});
    const t0 = Date.now();
    const {events} = await T.record(p, {browser: true, categories: 'cc,viz,toplevel'}, () => p.waitForTimeout(MS));
    const dt = (Date.now() - t0) / 1000;
    const d = events.filter(e => e.ph === 'X' && e.name === 'Display::DrawAndSwap');
    res[v].fps.push(d.length / dt); res[v].draw.push(d.reduce((a, e) => a + (e.tdur ?? e.dur) / 1000, 0) / Math.max(1, d.length));
    await p.close();
  }
  for (const v of vs) console.log(`${v.padEnd(9)} ${med(res[v].fps).toFixed(1).padStart(5)} fps  draw ${med(res[v].draw).toFixed(2).padStart(6)} ms/frame`);
  await b.close();
})();
