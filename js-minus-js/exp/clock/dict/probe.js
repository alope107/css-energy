// probe.js — the facts the static clock rests on, in headless Chrome against paint's serve.js (Cloudflare's _headers
// semantics: a placeholder goes into the header raw). The harness injects the elements; the clock page does it in CSS.
//   node exp/clock/dict/probe.js
// 1. Which Expires spellings that fit in one path segment Chrome parses: a dictionary registers for a future T and
//    not for a past one.
// 2. A dictionary stops answering when its T passes, with the page open.
// 3. A seconds field past 59 (17:02:75) is normalised, not refused.
const path = require('path'), { spawn } = require('child_process');
const B = require('../../../../shared/js/browser.js').profile('physics');
const PORT = 8790 + Math.floor(Math.random() * 100);
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const p2 = n => String(n).padStart(2, '0');
const parts = t => { const d = new Date(t); return { Y: d.getUTCFullYear(), M: MON[d.getUTCMonth()], m: p2(d.getUTCMonth() + 1),
  D: p2(d.getUTCDate()), W: DAY[d.getUTCDay()], hms: `${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}:${p2(d.getUTCSeconds())}` }; };
const FORMATS = {   // NSPR's PR_ParseTimeString skips , ; ( ) / and space; "-" before digits after a word is a zone offset
  'W,D,M,Y,hms,GMT': x => `${x.W},${x.D},${x.M},${x.Y},${x.hms},GMT`,
  'D,M,Y,hms':       x => `${x.D},${x.M},${x.Y},${x.hms}`,
  'D;M;Y;hms;GMT':   x => `${x.D};${x.M};${x.Y};${x.hms};GMT`,
  'M,D,Y,hms':       x => `${x.M},${x.D},${x.Y},${x.hms}`,
  '(D)M(Y)hms':      x => `(${x.D})${x.M}(${x.Y})${x.hms}`,
  'D-M-Y,hms':       x => `${x.D}-${x.M}-${x.Y},${x.hms}`,
  'D-M-Y-hms-GMT':   x => `${x.D}-${x.M}-${x.Y}-${x.hms}-GMT`,
  'ISO Z':           x => `${x.Y}-${x.m}-${x.D}T${x.hms}Z`,
  'RFC %20':         x => `${x.W},%20${x.D}%20${x.M}%20${x.Y}%20${x.hms}%20GMT`,
};

async function inject(p, kind, urls) {
  return p.evaluate(async ([kind, urls]) => {
    if (kind === 'dict') {
      for (const u of urls) { const l = document.createElement('link'); l.rel = 'compression-dictionary'; l.href = u; document.head.append(l); }
      return null;
    }
    return Promise.all(urls.map(u => new Promise(res => {
      const i = new Image(); i.onload = () => res(i.naturalWidth); i.onerror = () => res(0); i.src = u;
    })));
  }, [kind, urls]);
}

(async () => {
  const srv = spawn('node', [path.join(__dirname, '../../../../paint/serve.js'), path.join(__dirname, 'site'), String(PORT)], { stdio: 'ignore' });
  await new Promise(r => setTimeout(r, 500));
  const b = await B.launch();
  const ctx = await b.newContext();
  const p = await ctx.newPage();
  await p.goto(`http://localhost:${PORT}/`);
  await inject(p, 'dict', ['/p/dm/c1', '/p/de/c2']);
  await p.waitForTimeout(1500);
  const c = await inject(p, 'probe', ['/p/r/c1/1', '/p/r/c2/1']);
  console.log('0. controls decode? max-age=3600:', c[0] ? 'YES' : 'no', '  RFC Expires (no Cache-Control):', c[1] ? 'YES' : 'no');
  const now = Date.now(), rows = [];
  for (const [name, f] of Object.entries(FORMATS))
    for (const dt of [-3600e3, 3600e3]) rows.push({ name, dt, t: f(parts(now + dt)) });
  await inject(p, 'dict', rows.map((r, i) => `/p/d/k${i}/${r.t}`));
  await p.waitForTimeout(1500);
  const w = await inject(p, 'probe', rows.map((r, i) => `/p/r/k${i}/1`));
  console.log('1. registers?  (past T should not, future T should)');
  for (const name of Object.keys(FORMATS)) {
    const past = w[rows.findIndex(r => r.name === name && r.dt < 0)], fut = w[rows.findIndex(r => r.name === name && r.dt > 0)];
    console.log(`   ${name.padEnd(18)} past ${past ? 'YES' : 'no '}  future ${fut ? 'YES' : 'no '}  ${past === 0 && fut ? 'ok' : ''}`);
  }
  // 3. seconds past 59: the last minute's start + s, s = 60..99, either side of now
  const m0 = Math.floor(Date.now() / 60000) * 60000 - 60000, s = Math.floor((Date.now() - m0) / 1000);
  const sp = [s - 4, s + 4].filter(x => x >= 60 && x <= 99), xs = sp.map(x => { const q = parts(m0); return `${q.D},${q.M},${q.Y},${q.hms.slice(0, 6)}${x}`; });
  if (xs.length) {
    await inject(p, 'dict', xs.map((x, i) => `/p/d/s${i}/${x}`)); await p.waitForTimeout(1000);
    const ws = await inject(p, 'probe', xs.map((x, i) => `/p/r/s${i}/1`));
    console.log('3. seconds past 59 (now is', s, 's past', parts(m0).hms + '):', xs.map((x, i) => `${x} ${ws[i] ? 'ahead' : 'past'}`).join('  '));
  } else console.log('3. skipped: now is', s, 's past the last minute, outside 64..95');
  // 2. expiry with the page open
  const f = FORMATS['D,M,Y,hms'], T = Math.ceil((Date.now() + 5000) / 1000) * 1000, t = f(parts(T));
  await inject(p, 'dict', [`/p/d/x/${t}`]);
  await p.waitForTimeout(1000);
  const seq = [];
  for (let n = 1; n <= 10; n++) {
    const [x] = await inject(p, 'probe', [`/p/r/x/${n}`]);
    seq.push(`${((Date.now() - T) / 1000).toFixed(2)}s:${x ? 'alive' : 'gone'}`);
    await p.waitForTimeout(900);
  }
  console.log(`2. ${t}, probes at times relative to T:\n   ${seq.join('  ')}`);
  await b.close(); srv.kill();
})();
