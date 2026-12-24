// sim.js: a rigid3d engine (css-physics's page or css-fps's) without a browser: the page's own CSS compiled to JavaScript,
// one physics step per call, with lib/stepper.js's interface (harness only). Some 100 times the stepper's speed, so a
// change to the solver can be tried on hundreds of seeds in seconds (tools/invariants.js --sim).
//
// It reads what the browser reads: the @property rules and every rule on the chain of elements the solver runs on
// (#RB > .rz > #LR… > #LS > #LC > #LT > #LM > #LW > #LK > #LG > #L0 > #L1 …), gates included, from the built page (PLAIN=1). It models
// Chrome (../../engine/README.md): var() of a registered number keeps 6 significant digits, an <integer> rounds, a '*'
// property is its tokens, a gate reads the parent element, an undeclared property inherits or takes its initial value, and
// a register comes back from its element's offset, a float rounded down to 1/64 px. The mouse's page only: @media and
// @supports blocks are left out. Faithful: tools/simcheck.js steps both from the same states.
//   const S = sim(src)               // src: the page's HTML
//   S.names; S.base()                // every register; the page's start state
//   S.run(state, steps, keys)        // as stepper's run(), but not a promise: {rows, ms}
//   S.step(state, extra)             // one step: the next state; extra: more properties to read off the last level
//   sim(src, true).trace(state)      // one step's every value, in order: [[selector, property, value], …]
const {engineInfo} = require('./stepper.js');

// ---- CSS text to rules --------------------------------------------------------------------------------------------

// the text between the brackets that open at s[i]
function body(s, i) {
  const open = s[i], close = open === '{' ? '}' : ')';
  let d = 0;
  for (let j = i; j < s.length; j++) if (s[j] === open) d++; else if (s[j] === close && !--d) return [s.slice(i + 1, j), j + 1];
  throw new Error(`sim: no closing ${close}`);
}
// s cut at sep outside brackets
function split(s, sep) {
  const out = [];
  let d = 0, at = 0;
  for (let j = 0; j < s.length; j++) {
    const c = s[j];
    if (c === '(' || c === '{') d++; else if (c === ')' || c === '}') d--; else if (c === sep && !d) { out.push(s.slice(at, j)); at = j + 1; }
  }
  out.push(s.slice(at));
  return out;
}
const CHAIN = /^(#RB|\.rz|#LR\d+|#LS|#LC|#LT|#LM|#LW|#LK|#LG|#L\d+)$/;
// "b0 style(--a: 1) and style(--b: 0)" -> [[a, 1], [b, 0]]; null: not a gate this model knows
function gates(q) {
  const rest = q.replace(/style\(--[\w-]+: -?[\d.]+\)/g, '').replace(/^\s*[\w-]*\s*/, '').replace(/\band\b/g, '').trim();
  return rest ? null : [...q.matchAll(/style\(--([\w-]+): (-?[\d.]+)\)/g)].map(m => [m[1], +m[2]]);
}
function parsePage(src) {
  const css = [...src.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map(m => m[1]).join('\n').replace(/\/\*[\s\S]*?\*\//g, '');
  // name -> {syntax, inherits, initial}; {sel, when: [[prop, value]], decls: [[prop, text]]}; sel -> what it takes from its parent
  // with an explicit inherit
  const props = {}, rules = [], takes = {};
  let ini = null;
  const walk = (s, when) => {
    let i = 0;
    while (i < s.length) {
      const b = s.indexOf('{', i);
      if (b < 0) return;
      const pre = s.slice(i, b).trim(), [inner, next] = body(s, b);
      i = next;
      if (pre.startsWith('@property')) {
        const g = k => (inner.match(new RegExp(`(?:^|;)${k}:([^;]*)`)) || [])[1];
        props[pre.slice(12).trim()] = {syntax: g('syntax').replace(/'/g, ''), inherits: g('inherits') === 'true', initial: +(g('initial-value') || 0)};
      } else if (pre.startsWith('@container')) {
        const g = /#L|#RB|\.rz/.test(inner) ? gates(pre.slice(10)) : null;
        if (g) walk(inner, [...when, ...g]);
      } else if (!pre.startsWith('@')) {
        if (pre === '#INI' && !ini) ini = Object.fromEntries(split(inner, ';').filter(d => d.trim()).map(d => { const k = d.indexOf(':'); return [d.slice(0, k).trim().slice(2), +d.slice(k + 1)]; }));
        for (const sel of pre.split(',').map(x => x.trim()).filter(x => CHAIN.test(x))) {
          const all = split(inner, ';').map(d => d.trim()).filter(d => d.startsWith('--')).map(d => { const k = d.indexOf(':'); return [d.slice(2, k), d.slice(k + 1).trim()]; });
          for (const [n, v] of all) if (v === 'inherit') (takes[sel] ??= new Set()).add(n);
          const decls = all.filter(([, v]) => v !== 'inherit');
          if (decls.length) rules.push({sel, when, decls});
        }
      }
    }
  };
  walk(css, []);
  // the chain's elements, from the page: one without a rule still ends what isn't inherited
  const chain = [...new Set([...src.matchAll(/<div class="lv[^"]*"(?: id="(\w+)")?>/g)].map(m => (m[1] ? '#' + m[1] : '.rz')).filter(x => CHAIN.test(x)))];
  return {props, rules, takes, chain, ini: ini || {}};
}

// ---- calc() text to a tree: ['num', v] | ['var', name, fallback?] | [op, a, b] | ['fn', name, ...args] ---------------------

const TOKEN = /\s*(?:(-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)(px|rad|deg|%)?|(var|[a-z][\w-]*)\(|(--[\w-]+)|([-+*/(),])|([a-z][\w-]*))/iy;
function parse(text) {
  let at = 0, t;
  const next = () => { TOKEN.lastIndex = at; const m = TOKEN.exec(text); t = m && m[0].trim() ? m : null; if (m) at = TOKEN.lastIndex; if (!t && at < text.trimEnd().length) throw new Error(`sim: can't read ${text.slice(at, at + 60)}`); };
  const is = c => t && t[5] === c;
  const sum = () => { let a = product(); while (is('+') || is('-')) { const op = t[5]; next(); a = [op, a, product()]; } return a; };
  const product = () => { let a = unary(); while (is('*') || is('/')) { const op = t[5]; next(); a = [op, a, unary()]; } return a; };
  const unary = () => {
    if (!t) throw new Error(`sim: a value ends early: ${text.slice(0, 80)}`);
    if (t[1] !== undefined) { const v = ['num', +t[1] * (t[2] === 'deg' ? Math.PI / 180 : 1)]; next(); return v; }
    if (is('(')) { next(); const a = sum(); close(); return a; }
    if (t[3] === 'var') {
      next(); const name = t[4].slice(2); next();
      if (is(',')) { next(); const f = sum(); close(); return ['var', name, f]; }
      close(); return ['var', name];
    }
    if (t[3]) {
      const fn = t[3]; next();
      const args = [];
      if (fn === 'round' && t[6]) { args.push(t[6]); next(); next(); }     // round(down, x)
      while (true) { args.push(sum()); if (is(',')) next(); else break; }
      close();
      return fn === 'calc' ? args[0] : ['fn', fn, ...args];
    }
    throw new Error(`sim: can't read ${t[0]} in ${text.slice(0, 80)}`);
  };
  const close = () => { if (!is(')')) throw new Error(`sim: missing ) in ${text.slice(0, 80)}`); next(); };
  next();
  const a = sum();
  if (t) throw new Error(`sim: more after the value: ${text.slice(0, 80)}`);
  return a;
}
function reads(a, out = []) {
  if (a[0] === 'var') { out.push(a[1]); if (a[2]) reads(a[2], out); } else for (const x of a) if (Array.isArray(x)) reads(x, out);
  return out;
}

// ---- the runtime ---------------------------------------------------------------------------------------------------

const RUNTIME = `
const f64 = new Float64Array(1), u32 = new Uint32Array(f64.buffer);
const P10 = Array.from({length: 23}, (_, k) => +('1e' + k)), T = new Float64Array(700), E0 = new Int16Array(2100);
for (let k = 0; k < 700; k++) T[k] = +('1e' + (k - 340));     // T[e + 340] = 10^e
for (let b = 0; b < 2047; b++) E0[b] = Math.floor((b - 1023) * Math.LOG10E * Math.LN2 - 1e-9);
// a registered number as var() gives it: 6 significant digits
function r6(v) {
  if (v !== v || v === 0) return 0;
  const a = v < 0 ? -v : v;
  if (a > 3.4028234663852886e38) return v < 0 ? -3.40282e38 : 3.40282e38;
  f64[0] = a;
  let e = E0[u32[1] >>> 20];
  if (a >= T[e + 341]) e++;
  const s = 5 - e;
  if (s > 22) return +v.toPrecision(6);
  const r = s >= 0 ? Math.round(a * P10[s]) / P10[s] : Math.round(a / P10[-s]) * P10[-s];
  return v < 0 ? -r : r;
}
const int = v => (v !== v ? 0 : Math.floor(v + 0.5));
const mod = (a, b) => { const r = a % b; return r !== 0 && (r < 0) !== (b < 0) ? r + b : r; };
const clamp = (lo, x, hi) => Math.max(lo, Math.min(x, hi));
const sq = x => x * x, cube = x => x * x * x;
const hyp2 = (a, b) => Math.sqrt(a * a + b * b), hyp3 = (a, b, c) => Math.sqrt(a * a + b * b + c * c);
const U = v => v !== v;     // (a '*' property nothing declared)
`;
function js(a, ref) {
  const e = x => js(x, ref);
  switch (a[0]) {
    case 'num': return a[1] < 0 ? `(${a[1]})` : String(a[1]);
    case 'var': { const v = ref(a[1]); return a[2] ? `(U(${v}) ? ${e(a[2])} : ${v})` : v; }
    case '+': case '-': case '*': case '/': return `(${e(a[1])} ${a[0]} ${e(a[2])})`;
  }
  const [, fn, ...x] = a;
  switch (fn) {
    case 'min': case 'max': case 'abs': case 'sign': case 'sqrt': case 'sin': case 'cos': case 'tan': case 'atan2': case 'asin': case 'acos': case 'exp':
      return x.length === 1 && (fn === 'min' || fn === 'max') ? e(x[0]) : `Math.${fn}(${x.map(e)})`;
    case 'hypot': return x.length === 2 ? `hyp2(${x.map(e)})` : x.length === 3 ? `hyp3(${x.map(e)})` : `Math.hypot(${x.map(e)})`;
    case 'pow': return x[1][0] === 'num' && x[1][1] === 2 ? `sq(${e(x[0])})` : x[1][0] === 'num' && x[1][1] === 3 ? `cube(${e(x[0])})` : `Math.pow(${x.map(e)})`;
    case 'clamp': case 'mod': return `${fn}(${x.map(e)})`;
    case 'rem': return `(${e(x[0])} % ${e(x[1])})`;
    case 'round': {
      const mode = typeof x[0] === 'string' ? x.shift() : 'nearest', f = {nearest: v => `Math.floor(${v} + 0.5)`, down: v => `Math.floor(${v})`, up: v => `Math.ceil(${v})`, 'to-zero': v => `Math.trunc(${v})`}[mode];
      return x.length === 1 ? f(e(x[0])) : `(${f(`${e(x[0])} / ${e(x[1])}`)} * ${e(x[1])})`;
    }
  }
  throw new Error(`sim: ${fn}() isn't modelled`);
}

// ---- rules to a step function -----------------------------------------------------------------------------------------

// a level's declarations in an order that computes what's read first, in runs of one rule each
function schedule(ds, sel) {
  const by = new Map();
  for (const d of ds) { if (!by.has(d.prop)) by.set(d.prop, []); by.get(d.prop).push(d); }
  // (a pair's two reference faces exclude each other: each reads its own)
  const face = r => { const m = r.when.length === 1 && r.when[0][0].match(/^(p\d+_\d+)u([AB])$/); return m ? m.slice(1) : null; };
  const apart = (r, q) => { const a = face(r), b = face(q); return a && b && a[0] === b[0] && a[1] !== b[1]; };
  for (const d of ds) { d.wait = 0; d.then = []; }
  const edge = (a, b) => { a.then.push(b); b.wait++; };
  for (const d of ds) for (const p of new Set(d.reads)) for (const e of by.get(p) || []) if (e !== d && !apart(e.rule, d.rule)) edge(e, d);
  for (const list of by.values()) for (let k = 1; k < list.length; k++) if (!apart(list[k - 1].rule, list[k].rule)) edge(list[k - 1], list[k]);
  const ready = new Map(), push = d => { if (!ready.has(d.rule)) ready.set(d.rule, []); ready.get(d.rule).push(d); };
  ds.filter(d => !d.wait).forEach(push);
  const runs = [];
  let left = ds.length;
  while (left) {
    const [rule, list] = [...ready].filter(([, l]) => l.length).sort((a, b) => a[0].order - b[0].order)[0] || [];
    if (!rule) throw new Error(`sim: a cycle on ${sel}: ${ds.filter(d => d.wait > 0).slice(0, 5).map(d => d.prop)}`);
    const run = [];
    while (list.length) {
      const d = list.shift();
      run.push(d); left--;
      for (const n of d.then) if (!--n.wait) push(n);
    }
    runs.push({rule, ds: run});
  }
  return runs;
}

function compile(src, traced) {
  const {props, rules, takes, chain, ini} = parsePage(src), {regs, owner} = engineInfo(src);
  const state = new Set([...regs.map(r => r[2]), ...Object.keys(owner), 'now', 'gy', 'att', 'kick', 'rst']);
  const order = [...new Set([...chain, ...rules.map(r => r.sel)])];
  const rank = s => (s === '#RB' ? 0 : s === '.rz' ? 1 : /^#LR/.test(s) ? 2 + +s.slice(3) : {'#LS': 100, '#LC': 101, '#LT': 102, '#LM': 103, '#LW': 104, '#LK': 105, '#LG': 106}[s] ?? 200 + +s.slice(2));
  const taken = new Set(Object.values(takes).flatMap(t => [...t]));
  order.sort((a, b) => rank(a) - rank(b));
  const idx = {}, at = p => (idx[p] ??= Object.keys(idx).length);
  const kind = p => (props[p] ? props[p].syntax : '*');
  // each register's next value: its element's offset reads var(--N<field><i>, var(--<FIELD><i>)), or var(--N<name>)
  const nextOf = Object.fromEntries([...src.matchAll(/calc\(\(-?[\d.e]+ - var\(--(N\w+)(?:, var\(--(\w+)\))?\) \* [\d.e]+\) \* 1px\)/g)].map(m => [m[2] || m[1].slice(1), m[1]]));
  const regOut = new Set(Object.values(nextOf));
  const gate = new Set(rules.flatMap(r => r.when.map(w => w[0])));
  const levels = [];
  let k = 0;
  for (const sel of order) {
    const ds = [];
    for (const r of rules) if (r.sel === sel) {
      r.order = k++;
      for (const [prop, text] of r.decls) {
        if (state.has(prop) && rank(sel) < 200) continue;     // (the caller gives these)
        if (kind(prop) === '*' && /^A(\d+|N)$/.test(prop)) continue;     // (the containers' names)
        const ast = parse(ifs(text));
        ds.push({prop, ast, reads: reads(ast), rule: r});
      }
    }
    levels.push({sel, runs: schedule(ds, sel), ds, take: takes[sel] || new Set()});
  }
  const out = [RUNTIME, 'const TR = [];'];
  const body_ = [];
  let fn = 0, clear = [];     // clear: what the elements above set that isn't inherited and hasn't ended yet, [flag, [property …]]
  for (const {sel, runs, ds, take} of levels) {
    const conds = new Map(), cond = r => {
      if (!r.when.length) return 'true';
      const text = r.when.map(([p, v]) => `V[${at(p)}] === ${v}`).join(' && ');
      if (!conds.has(text)) conds.set(text, `g${sel.replace(/\W/g, '')}_${conds.size}`);
      return conds.get(text);
    };
    const count = new Map(), home = new Map();
    for (const d of ds) count.set(d.prop, (count.get(d.prop) || 0) + 1);
    for (const run of runs) for (const d of run.ds) home.set(d.prop, run);
    const shared = new Set();
    for (const run of runs) for (const d of run.ds) for (const p of d.reads) if (home.has(p) && home.get(p) !== run) shared.add(p);
    const calls = [], next = [];
    for (const run of runs) {
      const local = new Set(), lines = [], c = cond(run.rule);
      const ref = p => (local.has(p) ? `_${p.replace(/-/g, '$')}` : `V[${at(p)}]`);
      const resets = [];
      for (const d of run.ds) {
        const text = js(d.ast, ref), kd = kind(d.prop);
        const v = kd === '*' ? text : kd === '<integer>' ? `int(${text})` : `r6(${text})`;
        const own = props[d.prop] && !props[d.prop].inherits && count.get(d.prop) === 1 && !shared.has(d.prop) && !gate.has(d.prop) && !regOut.has(d.prop) && !taken.has(d.prop);
        if (own) { lines.push(`  const _${d.prop.replace(/-/g, '$')} = ${v};` + (traced ? ` TR.push(['${sel}', '${d.prop}', _${d.prop.replace(/-/g, '$')}]);` : '')); local.add(d.prop); }
        else {
          lines.push(`  V[${at(d.prop)}] = ${v};` + (traced ? ` TR.push(['${sel}', '${d.prop}', V[${at(d.prop)}]]);` : ''));
          if (props[d.prop] && !props[d.prop].inherits) resets.push(d.prop);
        }
      }
      out.push(`function rule${fn}(V) {     // ${sel} ${run.rule.when.map(w => w.join('=')).join(' ')}\n${lines.join('\n')}\n}`);
      calls.push(`  if (${c}) rule${fn}(V);`);
      if (resets.length) next.push([c, [...new Set(resets)]]);
      fn++;
    }
    // (what this element takes from its parent goes on, to end below it)
    const here = clear.map(([c, ps]) => [c, ps.filter(p => !take.has(p))]).filter(([, ps]) => ps.length), on = clear.map(([c, ps]) => [c, ps.filter(p => take.has(p))]).filter(([, ps]) => ps.length);
    body_.push(`  // ${sel}`, ...[...conds].map(([t, n]) => `  const ${n} = ${t};`), ...here.map(([c, ps]) => `  if (${c}) { ${ps.map(p => `V[${at(p)}] = ${props[p].initial};`).join(' ')} }`), ...calls);
    clear = [...on, ...next];
  }
  for (const p of [...state, ...regOut]) at(p);
  const names = Object.keys(idx), init = names.map(p => (kind(p) === '*' ? NaN : props[p] ? props[p].initial : NaN));
  out.push(`function step(V) {\n${body_.join('\n')}\n}`, 'return {step, r6, TR};');
  const {step, r6, TR} = new Function(out.join('\n'))();
  return {step, r6, TR, idx, INIT: Float64Array.from(init), regs, nextOf, owner, ini, size: names.length, code: out};
}
// if(style(--p: v): a; …; else: b) as arithmetic on the element's own properties: the flags it tests are 0 or 1 integers
function ifs(text) {
  for (let i; (i = text.search(/\bif\(/)) >= 0;) {
    const [inner, end] = body(text, i + 2);
    let out = null;
    for (const arm of split(inner, ';').map(s => s.trim()).filter(Boolean).reverse()) {
      const m = arm.match(/^else:([\s\S]*)$/), n = arm.match(/^style\(--([\w-]+): ?(-?[\d.]+)\): ?([\s\S]*)$/);
      if (m) out = `(${m[1]})`;
      else if (n && out) out = `(max(0, 1 - abs(var(--${n[1]}) - ${n[2]})) * (${n[3]}) + min(1, abs(var(--${n[1]}) - ${n[2]})) * ${out})`;
      else throw new Error(`sim: if() arm ${arm.slice(0, 60)}`);
    }
    text = text.slice(0, i) + out + text.slice(end);
  }
  return text;
}

function sim(src, traced = false) {
  const {step, r6, TR, idx, INIT, regs, nextOf, owner, ini, size} = compile(src, traced), V = new Float64Array(size);
  const names = regs.map(r => r[2]), slot = names.map(n => idx[n]), nslot = names.map(n => idx[nextOf[n]]);
  const base = {gy: 1600, att: 0, kick: 0, rst: 0, now: 0};
  for (const n of Object.keys(owner)) base[n] = 0;
  for (const [k, v] of Object.entries(ini)) { const n = k === 'gy' ? k : /^i[a-z]/.test(k) ? k.slice(1).toUpperCase() : /^i[A-Z]/.test(k) ? k.slice(1) : null; if (n && n in base) base[n] = v; }
  base.GYP = base.gy;
  const one = (cur, extra) => {
    V.set(INIT);
    for (const k in cur) if (idx[k] !== undefined) V[idx[k]] = r6(cur[k]);
    step(V);
    const next = {...cur};
    for (let j = 0; j < names.length; j++) {
      const [, , name, a, k] = regs[j];
      const n = V[nslot[j]], v = n === n ? n : V[slot[j]];     // (not simulated: the register keeps its value)
      next[name] = (a - Math.trunc(Math.fround(a - v * k) * 64) / 64) / k;
    }
    next.TP = 0; next.DB = 0.05;
    if (extra) for (const e of extra) next['@' + e] = V[idx[e]];
    return next;
  };
  return {
    trace: state => { TR.length = 0; one({...base, ...state, TP: 0, DB: 0.05}); return TR.splice(0); },
    names, base: () => ({...base}), step: (state, extra) => one({...base, ...state, TP: 0, DB: 0.05}, extra), idx, V,
    // each(state): called before every step, may change it (e.g. keep a body awake); or the stepper's {axis, norm}
    run(state, steps, keys, each) {
      if (each && typeof each === 'object') each = spinLimit(each);
      let cur = {...base, ...state, TP: 0, DB: 0.05};
      const rows = [keys.map(k => +cur[k])], t0 = performance.now();
      for (let s = 0; s < steps; s++) { if (each) each(cur); cur = one(cur); rows.push(keys.map(k => cur[k])); }
      return {rows, ms: (performance.now() - t0) / Math.max(1, steps)};
    },
  };
}

// stepper.js's limits on the spins: within +-axis rad/s per axis, as the live registers' range is, and norm rad/s
const spinLimit = ({axis = Infinity, norm = Infinity}) => cur => {
  for (let i = 0; `WX${i}` in cur; i++) {
    const ks = [`WX${i}`, `WY${i}`, `WZ${i}`], l = Math.hypot(...ks.map(k => cur[k])), f = norm && l > norm ? norm / l : 1;
    for (const k of ks) cur[k] = Math.max(-(axis || Infinity), Math.min(axis || Infinity, cur[k] * f));
  }
};

// the seeds shared out among JOBS (5) processes of file, niced: other work goes first (each started with --worker, sent a
// seed at a time, sending back {seed, …}): their answers in the seeds' order
function shareOut(file, args, seeds) {
  const {fork} = require('child_process'), jobs = +(process.env.JOBS || 5);
  return new Promise((done, fail) => {
    const todo = [...seeds], got = {};
    let open = 0;
    for (let k = 0; k < Math.min(jobs, seeds.length); k++) {
      const w = fork(file, [...args, '--worker'], {stdio: ['ignore', 'inherit', 'inherit', 'ipc']}), give = () => (todo.length ? w.send(todo.shift()) : w.disconnect());
      require('os').setPriority(w.pid, 10);
      open++;
      w.on('message', m => { got[m.seed] = m; give(); });
      w.on('exit', c => { if (c) fail(new Error(`a worker left with ${c}`)); else if (!--open) done(seeds.map(s => got[s])); });
      give();
    }
  });
}

module.exports = {sim, compile, shareOut};
