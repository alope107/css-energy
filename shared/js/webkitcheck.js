// webkitcheck.js [version…] — does each of shared/webkits.py's WebKit builds behave as the Safari it stands for? (harness
// only; `python3 shared/webkits.py check`). Pass/fail per version:
//   features   it has every CSS feature that Safari and the ones before it added, and none of the next ones' (when each came
//              to Safari: MDN's browser-compat-data 8.1.14)
//   bugs       the WebKit bugs the projects work around are there, or gone, as in that Safari
//   picture    webkit.js's picture() shows a 3D scene (page.screenshot() doesn't)
// Its page and its readings are safarirun.js's too, which asks a real Safari the same questions.
const W = require('./webkit.js'); let V;
// {name: [Safari version, property, value]}
const FEATURES = {
  'animation-timeline': ['26.0', 'animation-timeline', '--a'], 'anchor-size()': ['26.0', 'width', 'anchor-size(--a width)'], 'timeline-scope': ['26.0', 'timeline-scope', '--a'],
  'typed division': ['26.0', 'width', 'calc(1px * (100cqw / 2px))'], 'progress()': ['26.0', 'width', 'calc(1px * progress(1px, 0px, 2px))'],
  'field-sizing': ['26.2', 'field-sizing', 'content'], 'sibling-index()': ['26.2', 'z-index', 'sibling-index()'], 'random()': ['26.2', 'width', 'random(1px, 2px)'],
  'position-visibility': ['26.2', 'position-visibility', 'no-overflow'],
  'grid-lanes': ['26.4', 'display', 'grid-lanes'], 'math-depth': ['26.4', 'math-depth', 'auto-add'],
  'stretch': ['27.0', 'width', 'stretch'], 'overflow-anchor': ['27.0', 'overflow-anchor', 'none'], 'revert-rule': ['27.0', 'color', 'revert-rule'], 'alpha()': ['27.0', 'color', 'alpha(from red / 0.5)'],
  'if()': ['27.3', 'width', 'if(else: 1px)'], 'inherit()': ['27.3', 'width', 'inherit(--x)'], 'ident()': ['27.3', 'view-transition-name', 'ident("a" 1)'],
  'corner-shape': ['27.3', 'corner-shape', 'bevel'], 'calc-mix()': ['27.3', 'width', 'calc-mix(1px 50%, 2px)'],
};
const PAGE = `<!doctype html><meta charset=utf-8><style>
@property --x{syntax:'<number>';inherits:false;initial-value:0}
@property --n{syntax:'<integer>';inherits:false;initial-value:0}
@property --d{syntax:'<number>';inherits:false;initial-value:0}
@keyframes ax{to{--x:200}}
@keyframes an{from{--n:46}to{--n:47}}
#a{animation:ax 60s linear infinite}#a>i,#s>i{--x:inherit}
#t{container-type:inline-size;width:900px}#t>i{display:block;width:calc(tan(atan2(100cqw, 900px)) * 100px)}
#n{animation:an 1000s linear paused -400s}
#d{--d:0.00000012;opacity:calc(var(--d) * 5000000)}
.v{width:300px;height:200px;perspective:300px;background:#fff}
.v i{position:absolute;left:100px;top:50px;width:100px;height:100px;background:#c00;transform:rotateY(60deg) translateZ(80px)}
body{margin:0}</style>
<div class=v><i></i></div><div id=a><i></i></div><div id=s><i></i></div><div id=t><i></i></div><div id=n></div><div id=d></div>`;
// {name: [what it reads (below), the last Safari that has it ('': every one so far)]}: seen in Safari 26.6.2 on a Mac (the first
// two; bugs/README.md), and here in every build up to the one named
const BUGS = {
  'explicit inherit of a registered property goes stale (321094)': ['inherit', '27.0'],
  'tan(atan2()) of a relative length (323108)': ['tan', '26.4'],
  'an animated <integer> isn\'t rounded (327925)': ['integer', ''],
  'var() keeps 6 decimal places': ['places', ''],
};
const num = v => +(v === 'trunk' ? 99 : v);
// what a browser with PAGE open has of FEATURES: [names]
const features = p => p.evaluate(F => Object.keys(F).filter(k => CSS.supports(F[k][1], F[k][2])), FEATURES);
// what each of BUGS' readings says there: {inherit: [it has the bug, what was read], …}
const bugs = p => p.evaluate(async () => {
  const get = (q, k) => +getComputedStyle(document.querySelector(q)).getPropertyValue(k), raf = () => new Promise(r => requestAnimationFrame(r));
  get('#a>i', '--x'); get('#s>i', '--x');
  for (let k = 0; k < 20; k++) await raf();
  document.getElementById('s').style.setProperty('--x', 50);
  const a = [get('#a', '--x'), get('#a>i', '--x')], s = [get('#s', '--x'), get('#s>i', '--x')], tan = document.querySelector('#t>i').offsetWidth;
  return { inherit: [a[0] !== a[1] && s[0] !== s[1], `the child of an animated ${a[0]} has ${a[1]}, of a ${s[0]} set by script ${s[1]}`],
    tan: [Math.abs(tan - 162) < 1, `tan(45deg) is ${tan / 100}`],
    integer: [get('#n', '--n') % 1 !== 0, `${get('#n', '--n')}`], places: [get('#d', 'opacity') < 0.4, `1.2e-7 × 5000000 is ${get('#d', 'opacity')}`] };
});
// where these differ from the Safari `name`'s: {late: features it shouldn't have, lost: those it should, wrong: bugs there that should
// be gone, or the other way round}
const against = (name, has, got) => ({ late: has.filter(k => num(FEATURES[k][0]) > num(name)), lost: Object.keys(FEATURES).filter(k => num(FEATURES[k][0]) <= num(name) && !has.includes(k)),
  wrong: Object.entries(BUGS).filter(([, [k, last]]) => got[k][0] !== (!last || num(name) <= num(last))).map(x => x[0]) });
const NAMES = [...new Set(Object.values(FEATURES).map(f => f[0]))];      // (the Safaris that added any: one build each)
module.exports = { PAGE, FEATURES, BUGS, NAMES, features, bugs, against };

if (require.main === module) (async () => {
  V = require('./verdict.js')();
  const all = W.installed(), want = process.argv.slice(2);
  const missing = want.filter(w => !all.some(b => b.name === w));
  if (missing.length) throw new Error(`not installed: ${missing.join(', ')} (python3 shared/webkits.py get ${missing.join(' ')})`);
  for (const w of (want.length ? all.filter(b => want.includes(b.name)) : all).sort((a, b) => num(a.name) - num(b.name))) {
    process.env.WEBKIT = w.name;
    const b = await W.launch(), p = await b.newPage({ viewport: { width: 1000, height: 400 } });
    await p.setContent(PAGE);
    const has = await features(p), got = await bugs(p), { late, lost, wrong } = against(w.name, has, got);
    V.ok(`${w.name} features`, !late.length && !lost.length, `${b.version()}: ${has.length} of ${Object.keys(FEATURES).length}, as Safari ${w.name === 'trunk' ? 'to come' : w.safari.filter(s => /\./.test(s)).join(', ')}` +
      `${late.length ? `; has ${late.join(', ')} too early` : ''}${lost.length ? `; lacks ${lost.join(', ')}` : ''}`);
    V.ok(`${w.name} bugs`, !wrong.length, Object.entries(BUGS).map(([n, [k]]) => `${n}: ${got[k][0] ? 'there' : 'gone'} (${got[k][1]})`).join('; ') +
      (wrong.length ? `. Not as in Safari ${w.name}: ${wrong.join(', ')}` : ''));
    // the red square's box in the picture, against its box in 3D as layout has it
    const { width, height, data } = await W.picture(p, { raw: true });
    const box = [1e9, 1e9, -1, -1];
    for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) { const i = 4 * (y * width + x);
      if (data[i] > 150 && data[i + 1] < 90) { box[0] = Math.min(box[0], x); box[1] = Math.min(box[1], y); box[2] = Math.max(box[2], x + 1); box[3] = Math.max(box[3], y + 1); } }
    const want3d = await p.evaluate(() => { const r = document.querySelector('.v i').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
    const off = Math.max(...box.map((v, i) => Math.abs(v - want3d[i])));
    V.ok(`${w.name} picture`, off < 2, `${width}×${height}; the turned square drawn at ${box.join(' ')}, in 3D at ${want3d.map(v => v.toFixed(1)).join(' ')}`);
    await b.close();
  }
  V.done();
})().catch(e => V.crash(e));
