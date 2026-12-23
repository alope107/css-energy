// stepper.js: run a rigid3d engine (css-physics's page or css-fps's: the same solver, rigid3d.py) one physics step at a
// time, synchronously, from any state (harness only). The invariant checker's engine (tools/invariants.js,
// ../../../css-fps/tools/invariants.js).
//
// The live page steps when a style pass sees new registers (ARCHITECTURE.md §1): how many steps a frame runs depends on
// the frame's length, so a check that samples frames sees a load-dependent subset of the steps. Here the page's
// read-backs are stopped (animation-name: none on #LR1…, #LS; #LT, or css-fps's #LC above it, keeps only its clock) and
// the state is declared inline on #LS (#LT's own registers on #LT), so one forced style and layout (getBoundingClientRect) computes exactly
// one step: the next state is in the register elements' offsets (top/left = f(--N…), decoded as grabtest.js does).
// That next state is declared inline again, and so on: every step is seen, and machine load changes only the run's
// length. TP = 0 and DB = 0.05 make every pass a stepping one (#LT's live flag: solver/clock.py).
// Faithful to the live engine: a live run and a stepped run from the same state agree step for step in free flight and
// until contacts amplify the read-back's rounding (a pile is chaotic); the values pass through var()'s 6 significant
// digits either way (CLAUDE.md gotchas).
//   const S = await stepper(page, src)    // page: a Playwright page with the engine loaded; src: its HTML
//   S.names                               // every register (#LS's and #LT's)
//   await S.run(state, steps, keys)       // state: {register: value} over the page's own values; returns
//                                         // {rows: [[keys' values] per step, the start state first], ms: per step}
//   run(state, steps, keys, {axis, norm}): spins held within +-axis rad/s per axis, and to norm rad/s keeping their
//   direction. The live registers hold them within their range (gen3d.py RANGES, 150 per axis); without axis a stepped
//   spin can pass that
const REG_RE = /#(r\d+)\{view-timeline:([^;]*);top:([^;}]*)(?:;left:([^}]*))?\}/g;
const OFF_RE = /calc\(\((-?[\d.e]+) - var\(--(\w+)(?:, var\(--(\w+)\))?\) \* ([\d.e]+)\) \* 1px\)/;

// the register elements (id, axis 0 top / 1 left, register name, offset a, scale k: value = (a - offset) / k) and
// the element whose read-back animates each property (#LS, #LT or #LC, or a reader #LR<k>)
function engineInfo(src) {
  const regs = [];
  let slots = 0;
  // (two registers to an element, top and left; an odd one out has top alone: cssgraph/readback.py pack())
  for (const m of src.matchAll(REG_RE)) [m[3], m[4]].forEach((e, ax) => {
    if (e === undefined) return;
    const q = e.match(OFF_RE);
    if (!q) throw new Error(`stepper: can't read register ${m[1]}: ${e.slice(0, 120)}`);
    regs.push([m[1], ax, (q[3] || q[2]).replace(/^N/, ''), +q[1], +q[4]]);
  });
  for (const m of src.matchAll(REG_RE)) slots += m[2].split(',').length;
  if (!regs.length || regs.length !== slots) throw new Error(`stepper: read ${regs.length} registers from ${slots} timelines (#r<k>)`);
  const kf = {};
  for (const m of src.matchAll(/@keyframes (\w+)\{from\{--(\w+):/g)) kf[m[1]] = m[2];
  const owner = {};
  for (const m of src.matchAll(/#(LS|LT|LC|LR\d+|RB)\{animation-name:([^;]*);/g))
    for (const n of m[2].split(',')) if (kf[n]) owner[kf[n]] = m[1];
  const missing = regs.filter(r => !owner[r[2]]).map(r => r[2]);
  if (missing.length) throw new Error(`stepper: registers with no read-back: ${missing.join(' ')}`);
  // (#RB reads the later fingers' registers back, on touch screens only: the pages stepped here have a mouse, and none of them)
  const touch = Object.keys(owner).filter(k => owner[k] === 'RB');
  for (const k of touch) delete owner[k];
  return {regs: regs.filter(r => !touch.includes(r[2])), owner};
}

async function stepper(p, src) {
  const {regs, owner} = engineInfo(src);
  const names = regs.map(r => r[2]);
  // (in the page: snapshot every read-back value, stop the read-backs, declare the snapshot inline)
  await p.evaluate(([regs, owner]) => {
    const LS = document.getElementById('LS'), LT = document.getElementById('LT');
    const snap = {};
    for (const [k, el] of Object.entries(owner)) snap[k] = getComputedStyle(document.getElementById(el)).getPropertyValue('--' + k).trim();
    for (const e of document.querySelectorAll('[id^=LR],#LS')) e.style.animationName = 'none';
    (document.getElementById('LC') || LT).style.animationName = 'clk';
    const at = Object.fromEntries(Object.keys(owner).map(k => [k, /^L[TC]$/.test(owner[k]) ? LT : LS]));
    const els = regs.map(([id]) => document.getElementById(id));
    const set = st => { for (const k in st) if (k !== 'now') (at[k] || LS).style.setProperty('--' + k, st[k]); };
    set(snap);
    const read = o => {
      const box = new Map();
      regs.forEach(([, ax, name, a, k], j) => {
        const e = els[j], c = e.parentElement;
        if (!box.has(c)) box.set(c, c.getBoundingClientRect());
        const r = e.getBoundingClientRect(), cb = box.get(c);
        o[name] = (a - (ax ? r.left - cb.left : r.top - cb.top)) / k;
      });
      return o;
    };
    const base = Object.fromEntries(Object.entries(snap).map(([k, v]) => [k, isNaN(+v) || v === '' ? v : +v]));
    window.__stepper = {
      base,
      // steps from `state` (over the snapshot); the keys' values per step, the start first
      run(state, steps, keys, spin = {}) {
        let cur = {...base, ...state, TP: 0, DB: 0.05};
        const rows = [keys.map(k => +cur[k])];
        const t0 = performance.now();
        for (let s = 0; s < steps; s++) {
          set(cur);
          cur = read({...cur});
          if (spin.axis || spin.norm) for (const k in cur) if (/^WX\d+$/.test(k)) {
            const ks = ['WX', 'WY', 'WZ'].map(a => a + k.slice(2)), l = Math.hypot(...ks.map(a => cur[a])), f = spin.norm && l > spin.norm ? spin.norm / l : 1;
            for (const a of ks) { cur[a] *= f; if (spin.axis) cur[a] = Math.max(-spin.axis, Math.min(spin.axis, cur[a])); }
          }
          cur.TP = 0; cur.DB = 0.05;
          rows.push(keys.map(k => cur[k]));
        }
        return {rows, ms: (performance.now() - t0) / Math.max(1, steps)};
      },
    };
  }, [regs, owner]);
  return {
    names,
    base: () => p.evaluate(() => window.__stepper.base),
    run: (state, steps, keys, spin) => p.evaluate(([s, n, k, w]) => window.__stepper.run(s, n, k, w), [state, steps, keys, spin || {}]),
  };
}

module.exports = {stepper, engineInfo};
