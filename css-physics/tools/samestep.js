// node tools/samestep.js a.html b.html [steps=60] [scene…] : do two builds compute the same step? (PLAIN builds, Chromium; exit 1 if not)
// For a change to the engine that tools/same-output.sh and same-meaning.py can't follow (another element nest, other gates).
// Both pages are given the same state (lib/stepper.js: the read-backs stopped, the state declared, one step per layout), and
// every register's next place has to be the same to the last 1/64 px. A live run can't show that: it is chaotic, and one
// digit more or less in a read-back is another pile a second later.
// The states: a's own trajectory from each scene's start, `steps` steps, so falls, piles, sleep and waking all come up; and on
// every EVERY-th of them (12) the inputs: shake, gravity up and off, reset, a box and a ball held, presses that hit and
// miss, a held body let go, and everything asleep. Load changes nothing here.
const path = require('path'), fs = require('fs');
const {launch, open} = require('./lib/physics');
const {stepper, engineInfo} = require('./lib/stepper');
const V = require('../../shared/js/verdict.js')();

const held = 'body #app,body .gr,body .ptr{--att:1!important}body .ptr{animation:none!important;';
const at = (x, y) => `${held}--sx:${x}!important;--sy:${y}!important}`;
const app = v => `body #app{${v}!important}`;
const grab = (body, t) => ({GI: body + 1, GT: t, GOX: 5, GOY: -4, GOZ: 3});
// (name, css over both pages, registers over the state)
const inputs = (box, ball, n) => [
  ['shake', app('--kick:1')], ['gravity up', app('--gy:-1600')], ['zero g', app('--gy:0')], ['reset', app('--rst:1')],
  ['a box held', at(60, -120), grab(box, 0.8)], ...(ball < 0 ? [] : [['a ball held', at(-90, -60), grab(ball, 0.75)]]),
  ['a press', at(-60, 80), {GI: 0}], ['a press elsewhere', at(-120, 20), {GI: 0}], ['a press that missed', at(-400, -250), {GI: n + 1}],
  ['let go', '', grab(box, 0.8)], ['asleep', '', {SC: 99}]];

(async () => {
  const [fa, fb, steps = 60, ...only] = process.argv.slice(2), every = +(process.env.EVERY || 12);
  const b = await launch(), S = [];
  for (const f of [fa, fb]) {
    const p = await open(b, f, {viewport: {width: 1000, height: 800}}), src = fs.readFileSync(f, 'utf8');
    S.push({p, info: engineInfo(src).regs, s: await stepper(p, src), bodies: JSON.parse(src.match(/<!--BODYINFO (.*?)-->/)[1])});
  }
  const own = s => s.s.names.filter(n => !/^(TP|DB)$/.test(n)), names = own(S[0]), n = S[0].bodies.length;
  if ([...names].sort().join() !== own(S[1]).sort().join()) throw new Error('the pages have different registers');
  for (const s of S) s.at = names.map(k => s.info.find(r => r[2] === k));
  names.forEach((k, i) => { if (S[0].at[i].slice(3).join() !== S[1].at[i].slice(3).join()) throw new Error(`${k}: another range`); });
  const css = text => Promise.all(S.map(s => s.p.evaluate(text => {
    const e = document.getElementById('samestep') || document.head.appendChild(Object.assign(document.createElement('style'), {id: 'samestep'}));
    e.textContent = '#LT{--now:50!important}' + text;     // (the clock stopped: shake follows it)
  }, text)));
  const next = async (s, st) => {
    await s.s.run(st, 1, []);
    return s.p.evaluate(at => at.map(([id, ax]) => getComputedStyle(document.getElementById(id))[ax ? 'left' : 'top']), s.at);
  };
  const scenes = only.length ? only : await S[0].p.evaluate(() => [...document.querySelectorAll('[id^=sc-]')].map(e => e.id.slice(3)));
  const kinds = S[0].bodies.map(x => x.k), cases = [['free', ''], ...inputs(kinds.indexOf('box'), kinds.indexOf('sph'), n)];
  for (const scene of scenes) {
    for (const s of S) await s.p.evaluate(id => { document.getElementById(id).checked = true; }, 'sc-' + scene);
    const start = await S[0].p.evaluate(names => {
      const c = getComputedStyle(document.getElementById('INI'));
      return Object.fromEntries(names.map(k => [k, c.getPropertyValue('--i' + k.toLowerCase()).trim()]).filter(([, v]) => v !== '').map(([k, v]) => [k, +v]));
    }, names.filter(k => /\d$/.test(k)));
    await css('');
    const {rows} = await S[0].s.run(start, +steps, names), free = [];
    for (const [name, text, over = {}] of cases) {
      await css(text);
      let states = 0, differ = 0, worst = 0, where = '', moved = 0;
      for (let k = 0; k < rows.length; k += name === 'free' ? 1 : every) {
        const st = Object.fromEntries(names.map((q, i) => [q, rows[k][i]]));
        for (const q in over) for (const m of names) if (m === q || q === 'SC' && /^SC\d/.test(m)) st[m] = over[q];
        const [x, y] = await Promise.all(S.map(s => next(s, st)));
        states++;
        if (name === 'free') free[k] = x;
        moved += x.filter((v, i) => v !== free[k][i]).length;
        const off = names.map((q, i) => [Math.abs(parseFloat(x[i]) - parseFloat(y[i])), q, x[i], y[i]]).filter(([d, , u, v]) => u !== v || !(d === 0));
        if (off.length) {
          differ++;
          const w = off.reduce((a, c) => (c[0] > a[0] ? c : a));
          if (!where || w[0] > worst) { worst = w[0]; where = `step ${k}, ${off.length} registers, ${w[1]}: ${w[2]} and ${w[3]}`; }
        }
      }
      // (an input that changes nothing in a says nothing about b)
      const idle = name !== 'free' && !moved;
      V.ok(`${scene} ${name}`, !differ && !idle, `${states} states, ${names.length} registers` + (differ ? `: ${differ} differ (${where})` : '') + (idle ? ': the input changed nothing' : ''));
    }
  }
  await b.close();
  V.done();
})().catch(e => { console.error(e); process.exit(2); });
