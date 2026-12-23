// engine/check.js — does this Chrome still behave the way css-physics and js-minus-js depend on? (harness only)
//
//   node engine/check.js [--profile physics|fontcpu|both] [probe-id …]      (from the repo root; default: both)
//
// Each probe tests one documented engine fact on a minimal page and checks a control on the same page: a case that
// must behave normally whatever the fact, so a probe that can't observe anything (a typo, a missing feature) is
// reported as BROKEN rather than as a pass or a fail.
//   PASS    the fact holds
//   FAIL    the control behaves but the fact doesn't: Chrome changed. Re-read the notes that cite it before relying on them.
//   BROKEN  the control failed: the probe itself is wrong, or the feature it uses is gone
//   WATCH   (watch probes) a missing feature both projects would use if Chrome shipped it; "changed" means it shipped
// Each probe prints `PASS <profile>/<id>: claim` (its readings on the next line), `FAIL …` (BROKEN ones say so), or
// for a watch probe `WATCH …` / `WATCH-CHANGED …` (no verdict); then `PASS n/n` or `FAIL k of n: probes`
// (shared/js/verdict.js). Exits 1 on any FAIL or BROKEN, 2 if the harness crashed. Run it after every Chrome upgrade (the devcontainer's Playwright image tag).
// The facts and where each project relies on them: engine/README.md.
const fs = require('fs'), os = require('os'), path = require('path');
const { profile } = require('../shared/js/browser.js');
const V = require('../shared/js/verdict.js')();

const N = n => `@property --${n.name}{syntax:'${n.syntax || '<integer>'}';inherits:${n.inherits ? 'true' : 'false'};initial-value:${n.init ?? 0}}`;
const html = (css, body) => `<!doctype html><meta charset="utf-8"><style>${css}</style><body>${body}</body>`;
const prop = (id, name) => getComputedStyle(document.getElementById(id)).getPropertyValue(name).trim();

const PROBES = [
  {
    id: 'style-int-256', kind: 'fact',
    claim: '@container style(--v: N) never matches a calc()-computed registered <integer> of 256 or more',
    docs: 'js-minus-js docs/ENGINE_NOTES.md 1; CLAUDE.md pitfalls',
    page: () => html(N({ name: 'v' }) + '.c{--v:calc(var(--a) * 1)}.l{--v:256}i{--o:0}' +
      [255, 256, 1000].map(n => `@container style(--v: ${n}){.n${n}{--o:1}}`).join(''),
      [255, 256, 1000].map(n => `<div class=c style="--a:${n}"><i class=n${n} id=c${n}></i></div>`).join('') + '<div class=l><i class=n256 id=lit></i></div>'),
    read: () => ({ c255: prop('c255', '--o'), c256: prop('c256', '--o'), c1000: prop('c1000', '--o'), lit256: prop('lit', '--o') }),
    judge: r => ({ control: r.c255 === '1', holds: r.c256 === '0' && r.c1000 === '0',
      note: `computed 255 matches: ${r.c255 === '1'}; computed 256 / 1000: ${r.c256 === '1'} / ${r.c1000 === '1'}; literal 256 (not covered by the fact): ${r.lit256 === '1'}` }),
  },
  {
    id: 'var-6-digits', kind: 'fact',
    claim: 'a calc()-computed registered <integer>, or any registered <number>, keeps 6 significant digits when it crosses var()',
    docs: 'js-minus-js ENGINE_NOTES.md 2 (1048575 reads back as 1048580: keep words |v| < 2^19); css-physics CLAUDE.md (6 bodies per decimal word)',
    page: () => html(['r', 'x', 'd', 'y'].map(n => N({ name: n })).join('') + ['xn', 'yn', 'dn'].map(n => N({ name: n, syntax: '<number>' })).join('') +
      '#c7{--r:1048000;--x:calc(var(--r) + 575);--d:calc(var(--x) - 1048570);--y:var(--x)}#c6{--r:123000;--x:calc(var(--r) + 456);--d:calc(var(--x) - 123450)}' +
      '#l7{--x:1048575;--d:calc(var(--x) - 1048570)}#n8{--xn:1234.5678;--yn:var(--xn);--dn:calc((var(--yn) - 1234) * 10000)}',
      '<i id=c7></i><i id=c6></i><i id=l7></i><i id=n8></i>'),
    read: () => ({ calc7: +prop('c7', '--d'), calc6: +prop('c6', '--d'), lit7: +prop('l7', '--d'), num8: +prop('n8', '--dn'), plain7: prop('c7', '--y'), ser7: prop('c7', '--x') }),
    judge: r => ({ control: r.calc6 === 6, holds: r.calc7 === 10 && Math.abs(r.num8 - 5700) < 1,
      note: `calc() 1048575 serializes as ${r.ser7} and reads ${1048570 + r.calc7} in calc() (exact 1048575); 123456 exact: ${r.calc6 === 6}; ` +
        `1234.5678 reads 1234 + ${r.num8 / 10000}; observed, not part of the fact: a literal 1048575 reads ${1048570 + r.lit7}, and plain --y: var(--x) of the calc() value gives ${r.plain7} (invalid as an <integer>: the initial value)` }),
  },
  {
    id: 'style-bool', kind: 'fact',
    claim: 'style(--x) with no value is true iff a registered --x differs from its initial value (any other value, not just 1); an unregistered --x iff it is declared',
    docs: 'css-physics CLAUDE.md (BOOLQ; the style(--GIr) grab bug), docs/BENCHMARKS.md §2 feature support',
    page: () => html(N({ name: 'f' }) + N({ name: 'g', init: 7 }) + 'i{--o:0}@container style(--f){.qf{--o:1}}@container style(--g){.qg{--o:1}}@container style(--u){.qu{--o:1}}',
      [['f0', '--f:0', 'qf'], ['f1', '--f:1', 'qf'], ['f2', '--f:2', 'qf'], ['g7', '--g:7', 'qg'], ['g0', '--g:0', 'qg'], ['u0', '--u:0', 'qu'], ['un', '', 'qu']]
        .map(([id, st, q]) => `<div style="${st}"><i class=${q} id=${id}></i></div>`).join('')),
    read: () => Object.fromEntries(['f0', 'f1', 'f2', 'g7', 'g0', 'u0', 'un'].map(id => [id, prop(id, '--o') === '1'])),
    judge: r => ({ control: r.f1, holds: !r.f0 && r.f2 && !r.g7 && r.g0 && r.u0 && !r.un, note: JSON.stringify(r) }),
  },
  {
    id: 'style-range', kind: 'fact',
    claim: 'range style queries work: style(--h > 5)',
    docs: 'css-physics docs/BENCHMARKS.md §2 (1.7 µs per rule); CLAUDE.md',
    page: () => html(N({ name: 'h' }) + 'i{--o:0}@container style(--h > 5){.r{--o:1}}@container style(--h: 7){.e{--o:1}}',
      '<div style="--h:7"><i class=r id=r7></i><i class=e id=e7></i></div><div style="--h:3"><i class=r id=r3></i></div>'),
    read: () => ({ e7: prop('e7', '--o'), r7: prop('r7', '--o'), r3: prop('r3', '--o') }),
    judge: r => ({ control: r.e7 === '1', holds: r.r7 === '1' && r.r3 === '0', note: JSON.stringify(r) }),
  },
  {
    id: 'if-style', kind: 'fact',
    claim: 'if(style(--k: v): a; else: b) selects by a custom property',
    docs: 'js-minus-js display: if(style(--ccgo: 1): …) and read ports; css-physics experiments (r_if)',
    page: () => html(N({ name: 'k' }) + '.w{height:1px;width:if(style(--k: 1): 10px; else: 20px)}', '<div class=w id=a style="--k:1"></div><div class=w id=b style="--k:0"></div><div id=c style="width:30px;height:1px"></div>'),
    read: () => ({ a: document.getElementById('a').getBoundingClientRect().width, b: document.getElementById('b').getBoundingClientRect().width, c: document.getElementById('c').getBoundingClientRect().width }),
    judge: r => ({ control: r.c === 30, holds: r.a === 10 && r.b === 20, note: JSON.stringify(r) }),
  },
  {
    id: 'if-lookup', kind: 'fact',
    claim: "a style() test in if() compares a registered integer with var() or calc() of one, past 255 too, in an @function on the caller's; an `inherit` branch keeps the parent's value; `and (not style())` parses",
    docs: 'js-minus-js ENGINE_NOTES.md 121 (the CPU: a read compares its tag with the set\'s two; a commit keeps the words it doesn\'t write)',
    page: () => html(['T', 'W'].map(name => N({ name, inherits: true })).join('') + ['b', 'ta', 'r1', 'r2', 'r3', 'r4'].map(name => N({ name })).join('') +
      '@function --f() { result: if(style(--T: var(--ta)): 1; style(--T: calc(var(--ta) + 1)): 2; else: 3); }' +
      '#p{--T:5003;--W:77} .q{--b:2500;--ta:calc(2 * var(--b) + 2);--r1:if(style(--T: calc(var(--ta) + 1)): 1; else: 2);--r2:--f();--r3:if(style(--T: var(--ta)): 1; else: 2);' +
      '--r4:if(style(--b: 2500) and (not style(--T: 0)): 1; else: 2);--W:if(style(--b: 1): 5; else: inherit)}', '<div id=p><div class=q id=q></div></div>'),
    read: () => { const c = getComputedStyle(document.getElementById('q')); return Object.fromEntries(['r1', 'r2', 'r3', 'r4', 'W', 'ta'].map(n => [n, c.getPropertyValue('--' + n)])); },
    judge: r => ({ control: r.ta === '5002', holds: r.r1 === '1' && r.r2 === '2' && r.r3 === '2' && r.r4 === '1' && r.W === '77', note: JSON.stringify(r) }),
  },
  {
    id: 'named-query', kind: 'fact',
    claim: "@container n style(…) asks the nearest ancestor named n, past nearer ones that aren't; container-name takes an if()",
    docs: 'js-minus-js ENGINE_NOTES.md 122 (the CPU\'s stopped levels all ask the element that stopped the chain)',
    page: () => html(N({ name: 'v' }) + N({ name: 'on', inherits: true }) + '.m{--v:1;container-name:if(style(--on: 1): n; else: none)} .y{--v:2} .z{width:10px;height:1px}' +
      '@container n style(--v: 1) { .z{width:20px} } @container n style(--v: 2) { .z{width:30px} }',
      '<div style="--on:1"><div class=m><div class=y><div class=z id=a></div></div></div></div><div style="--on:0"><div class=m><div class=y><div class=z id=b></div></div></div></div>'),
    read: () => ({ a: document.getElementById('a').getBoundingClientRect().width, b: document.getElementById('b').getBoundingClientRect().width }),
    judge: r => ({ control: r.b === 10, holds: r.a === 20, note: JSON.stringify(r) }),
  },
  {
    id: 'anchor-last', kind: 'fact',
    claim: 'when several elements share an anchor name, anchor-size() reads the last one in tree order',
    docs: 'js-minus-js ENGINE_NOTES.md 21 (compiler overlays override RAM leaves)',
    page: () => html('.box{position:relative;width:200px;height:50px}.a1,.a2,.s{height:5px}.a1{anchor-name:--q;width:10px}.a2{anchor-name:--q;width:20px}.s{anchor-name:--s;width:33px}' +
      '.rd{position:absolute;height:1px;width:anchor-size(--q width)}.rs{position:absolute;height:1px;width:anchor-size(--s width)}',
      '<div class=box><div class=a1></div><div class=a2></div><div class=s></div><div class=rd id=rd></div><div class=rs id=rs></div></div>'),
    read: () => ({ shared: document.getElementById('rd').getBoundingClientRect().width, solo: document.getElementById('rs').getBoundingClientRect().width }),
    judge: r => ({ control: r.solo === 33, holds: r.shared === 20, note: `shared name reads ${r.shared} (first 10, last 20); single anchor ${r.solo}` }),
  },
  {
    id: 'anchor-hidden', kind: 'fact',
    claim: 'an element in a display: none subtree is no anchor: anchor-size(--n width, fallback) reads the fallback',
    docs: 'js-minus-js ENGINE_NOTES.md 42 (sparse RAM groups)',
    page: () => html('.box{position:relative;width:200px;height:50px}.h{display:none}.a{width:40px;height:2px}.r{position:absolute;height:1px}',
      '<div class=box><div class=h><div class=a style="anchor-name:--hid"></div></div><div class=a style="anchor-name:--vis"></div>' +
      '<div class=r id=rh style="width:anchor-size(--hid width, 33px)"></div><div class=r id=rv style="width:anchor-size(--vis width, 33px)"></div></div>'),
    read: () => ({ hidden: document.getElementById('rh').getBoundingClientRect().width, visible: document.getElementById('rv').getBoundingClientRect().width }),
    judge: r => ({ control: r.visible === 40, holds: r.hidden === 33, note: JSON.stringify(r) }),
  },
  {
    // rows of 50px in a 300px scroller; a row's ::after (10px tall, at the row's top) has view progress (300 - top) / 310:
    // 0.968, 0.806, 0.645, 0.484, named --r0 .. --r3 between the midpoints. Row 1 is nested in a wrapper.
    id: 'anchor-view-name', kind: 'fact', wait: 400,
    claim: 'a discrete anchor-name animation on a view timeline names each ::after by the row it shows in, nested or not, and anchor-size() reads the animated name',
    docs: 'js-minus-js ENGINE_NOTES.md 77 (the editor scan names its rows)',
    page: () => html('.sc{height:300px;overflow:hidden}.r{height:50px}.r::after{content:"";display:inline-block;vertical-align:top;height:10px;width:var(--w);' +
      'animation:nm auto linear;animation-timeline:view()}@keyframes nm{0%,40%{anchor-name:none}40.1%,56.4%{anchor-name:--r3}56.6%,72.5%{anchor-name:--r2}' +
      '72.7%,88.6%{anchor-name:--r1}88.8%,100%{anchor-name:--r0}}.st{width:7px;height:2px;anchor-name:--st}.p{position:absolute;height:1px}',
      '<div class=sc><div class=r style="--w:10px"></div><div><div class=r style="--w:20px"></div></div><div class=r style="--w:30px"></div><div class=r style="--w:40px"></div></div>' +
      '<div class=st></div>' + [0, 1, 2, 3].map(k => `<div class=p id=p${k} style="width:anchor-size(--r${k} width, 1px)"></div>`).join('') +
      '<div class=p id=ps style="width:anchor-size(--st width, 1px)"></div>'),
    read: () => ({ rows: [0, 1, 2, 3].map(k => document.getElementById('p' + k).getBoundingClientRect().width), stat: document.getElementById('ps').getBoundingClientRect().width }),
    judge: r => ({ control: r.stat === 7, holds: r.rows.join() === '10,20,30,40', note: `rows read ${r.rows.join(', ')} (10, 20, 30, 40 if each is named by its row); a static anchor ${r.stat}` }),
  },
  {
    id: 'hidden-timeline', kind: 'fact',
    claim: 'a view timeline whose subject is in a content-visibility: hidden subtree stays active and says what it said when the subject was last laid out; a subject never laid out has none',
    docs: 'css-physics docs/ARCHITECTURE.md §1 "The lock"',
    // (a register as css-physics has it: top 99 is 0, top -1 is 100, so --x is 99 - --p; #y's was never shown)
    page: () => html(N({ name: 'x', syntax: '<number>' }) + N({ name: 'p', inherits: true }) + '@keyframes x{from{--x:0}to{--x:100}}' +
      '.w{timeline-scope:--t}.k{contain:strict;width:100px;height:99px}.h>.k{content-visibility:hidden}.s{overflow:hidden;position:relative;width:100px;height:99px}' +
      '.s>i{position:absolute;top:calc(var(--p) * 1px);width:1px;height:1px;view-timeline:--t block}' +
      '.w>b{--x:-5;animation:x linear both;animation-duration:auto;animation-timeline:--t}',
      ['x', 'y'].map(id => `<div class="w${id === 'y' ? ' h' : ''}" style="--p:20" id=w${id}><b id=${id}></b><div class=k><div class=s><i></i></div></div></div>`).join('')),
    read: () => ({ first: +prop('x', '--x'), never: +prop('y', '--x') }),
    act: async p => {
      const at = (top, hidden) => p.evaluate(([top, hidden]) => new Promise(ok => {
        const w = document.getElementById('wx'), after = n => requestAnimationFrame(() => (n ? after(n - 1) : ok(+prop('x', '--x'))));
        w.style.setProperty('--p', top); w.classList.toggle('h', hidden); after(3);
      }), [top, hidden]);
      return { shown: await at(49, false), hidden: await at(9, true), again: await at(9, false) };
    },
    judge: r => ({ control: r.first === 79 && r.shown === 50 && r.again === 90, holds: r.hidden === 50 && r.never === -5, note: JSON.stringify(r) }),
  },
  {
    id: 'html-nesting-512', kind: 'fact',
    claim: 'the HTML parser stops nesting at 512 elements; XHTML nests as deep as the markup',
    docs: 'js-minus-js ENGINE_NOTES.md 19, CLAUDE.md (pages must be XHTML)',
    pages: () => ({
      html: '<!doctype html><body>' + '<div>'.repeat(600) + '<i id=deep></i>' + '</div>'.repeat(600) + '</body>',
      xhtml: '<html xmlns="http://www.w3.org/1999/xhtml"><head><meta charset="utf-8"/></head><body>' + '<div>'.repeat(600) + '<i id="deep"/>' + '</div>'.repeat(600) + '</body></html>',
    }),
    read: () => { let d = 0; for (let e = document.getElementById('deep'); e; e = e.parentElement) d++; return d; },
    judge: r => ({ control: r.xhtml >= 600, holds: r.html < 600, note: `depth of the innermost element: HTML ${r.html}, XHTML ${r.xhtml} (600 nested divs)` }),
  },
  {
    id: 'font-resets-fvs', kind: 'fact',
    claim: 'the font shorthand resets font-variation-settings declared before it',
    docs: 'css-physics CLAUDE.md; js-minus-js ENGINE_NOTES.md 8',
    page: () => html('', `<i id=a style="font-variation-settings:'wght' 700;font:16px serif"></i><i id=b style="font:16px serif;font-variation-settings:'wght' 700"></i>`),
    read: () => ({ before: getComputedStyle(document.getElementById('a')).fontVariationSettings, after: getComputedStyle(document.getElementById('b')).fontVariationSettings }),
    judge: r => ({ control: /wght/.test(r.after), holds: r.before === 'normal', note: JSON.stringify(r) }),
  },
  {
    id: 'play-state-base', kind: 'fact',
    claim: "animation-play-state computed from an element's own animated custom property doesn't pause its animations (Blink reads it from the base style)",
    docs: 'js-minus-js ENGINE_NOTES.md 9 (the original probe is lost; this is the literal reading)',
    page: () => html(N({ name: 'p' }) + N({ name: 'z', syntax: '<number>' }) + '@keyframes setp{from{--p:1}to{--p:1}}@keyframes spin{from{--z:0}to{--z:100}}' +
      '#an{animation:setp 1000s linear infinite,spin 10s linear infinite}#st{--p:1;animation:spin 10s linear infinite}' +
      '#an,#st{animation-play-state:if(style(--p: 1): paused; else: running)}',
      '<i id=an></i><i id=st></i>'),
    wait: 600,
    read: () => { const z = id => +getComputedStyle(document.getElementById(id)).getPropertyValue('--z');
      return { animated: z('an'), static: z('st'), animatedState: getComputedStyle(document.getElementById('an')).animationPlayState, p: prop('an', '--p') }; },
    judge: r => ({ control: r.static === 0, holds: r.animated > 0, note: `animated flag (--p = ${r.p}, computed play state "${r.animatedState}"): --z ${r.animated.toFixed(2)}; static flag: --z ${r.static}` }),
  },
  // ---- touch: paint's input (gestures) and the fingers of css-fps and css-physics (shared/py/fingers.py). The touches go through
  // Chromium's touch and gesture handling (CDP touch events, on a touch-emulated phone viewport): touch slop, scroll latching,
  // axis locking, flings.
  {
    id: 'touch-snap-defer', kind: 'fact', ctx: 'touch',
    claim: 'a scroll-snap container re-snaps after a layout change at once, except while a scroll gesture is active anywhere on the page: then it waits until the gesture ends',
    docs: 'paint ARCHITECTURE.md (the follower .fo, --held); Blink LocalFrameView::ShouldDeferLayoutSnap',
    page: () => html('body{margin:0;timeline-scope:--ix,--iy}#I{width:300px;height:300px;overflow:scroll;scroll-timeline:--ix x,--iy y}#I>div{width:900px;height:900px}' +
      '#O{width:10px;height:10px;overflow:hidden;scroll-snap-type:both mandatory}#O>i{display:block;position:relative;width:1000px;height:1000px}' +
      '#T{position:absolute;width:1px;height:1px;scroll-snap-align:start;animation:fx linear both,fy linear both;animation-timeline:--ix,--iy}' +
      '@keyframes fx{from{left:0}to{left:600px}}@keyframes fy{from{top:0}to{top:600px}}',
      '<div id=I><div></div></div><div id=O><i><i id=T></i></i></div>'),
    act: async (p, T) => {
      const off = () => p.evaluate(() => [I.scrollLeft, I.scrollTop, O.scrollLeft, O.scrollTop].map(Math.round));
      await p.evaluate(() => I.scrollTo(100, 100)); await p.waitForTimeout(100); const prog = await off();   // a programmatic scroll: O follows
      await T('touchStart', 150, 150); for (let k = 1; k <= 8; k++) { await T('touchMove', 150 - 8 * k, 150 - 6 * k); await p.waitForTimeout(16); }
      await p.waitForTimeout(150); const mid = await off(); await T('touchEnd'); await p.waitForTimeout(150);
      return { prog, mid, end: await off() };
    },
    read: () => ({}),
    judge: r => ({ control: r.prog[2] === r.prog[0] && r.prog[3] === r.prog[1] && r.end[0] !== r.prog[0],
      holds: r.mid[2] === r.prog[2] && r.mid[0] !== r.prog[0] && r.end[2] === r.end[0] && r.end[3] === r.end[1],
      note: `follower after a programmatic scroll ${r.prog.slice(2)} (scroller ${r.prog.slice(0, 2)}); mid-drag ${r.mid.slice(2)} (scroller ${r.mid.slice(0, 2)}); after the finger lifts ${r.end.slice(2)} (scroller ${r.end.slice(0, 2)})` }),
  },
  {
    id: 'scroll-axis-lock', kind: 'fact', ctx: 'touch',
    claim: 'scroll-axis-lock: none stops a touch drag that starts nearly horizontal from being locked to the horizontal axis',
    docs: 'paint ARCHITECTURE.md (the drawing surface)',
    page: () => html('body{margin:0}.s{position:absolute;left:0;width:300px;height:200px;overflow:scroll}.s>div{width:900px;height:900px}#a{top:0}#b{top:250px;scroll-axis-lock:none}',
      '<div class=s id=a><div></div></div><div class=s id=b><div></div></div>'),
    act: async (p, T) => {
      const drag = async y => { await T('touchStart', 250, y); for (let k = 1; k <= 12; k++) { await T('touchMove', 250 - 10 * k, y - 4 * k); await p.waitForTimeout(16); } await T('touchEnd'); await p.waitForTimeout(300); };
      await drag(150); await drag(400);
      return p.evaluate(() => ({ a: [a.scrollLeft, a.scrollTop], b: [b.scrollLeft, b.scrollTop] }));
    },
    read: () => ({}),
    judge: r => ({ control: r.a[0] > 80 && r.a[1] === 0, holds: r.b[0] > 80 && r.b[1] > 30,
      note: `drag (-120, -48): default ${r.a} (locked to x), scroll-axis-lock:none ${r.b}` }),
  },
  {
    id: 'smil-touch', kind: 'fact', ctx: 'touch',
    claim: "an SVG <set> that begins on an element's touchstart and ends 1 ms after its touchend is active exactly while a finger is on it: a still one too, whatever another finger does",
    docs: 'shared/py/fingers.py (the latches)',
    page: () => html('body{margin:0;touch-action:none}#a,#b{position:absolute;left:20px;width:150px;height:150px}#a{top:20px}#b{top:300px}',
      '<div id=a></div><div id=b></div>' + ['a', 'b'].map(i => `<svg id=s${i}><set attributeName="class" to="on" begin="${i}.touchstart;${i}.touchmove" end="${i}.touchend+0.001s;${i}.touchcancel+0.001s" restart="whenNotActive"/></svg>`).join('')),
    act: async (p, T, F) => {
      await p.evaluate(() => { window.EV = ''; for (const e of ['touchstart', 'touchend']) addEventListener(e, ev => { EV += ev.target.id + (e === 'touchstart' ? '+' : '-'); }); });
      const on = async ms => { await p.waitForTimeout(ms); return p.evaluate(() => ['sa', 'sb'].map(i => getComputedStyle(document.getElementById(i)) && document.getElementById(i).className.animVal || '-').join(' ')); };
      const r = [await on(50)]; await F.down(0, [90, 90]); r.push(await on(700)); await F.down(1, [90, 370]); r.push(await on(50));
      await F.lift(0); r.push(await on(50)); await F.down(0, [90, 90]); await F.lift(1); r.push(await on(50)); await F.lift(0); r.push(await on(50));
      return { r, ev: await p.evaluate(() => EV) };
    },
    read: () => ({}),
    judge: r => ({ control: r.ev === 'a+b+a-a+b-a-', holds: r.r.join('|') === '- -|on -|on on|- on|on -|- -',
      note: `the two classes: before ${r.r[0]}; a finger on the first, still ${r.r[1]}; another on the second ${r.r[2]}; the first lifts ${r.r[3]}; lands again, the second lifts ${r.r[4]}; none ${r.r[5]} (events ${r.ev})` }),
  },
  {
    id: 'range-finger', kind: 'fact', ctx: 'touch',
    claim: 'a range input takes the value where a finger lands on it and follows that finger outside its box, another finger being down elsewhere; with a rotation (rotate(0deg) will do) whichever way the finger goes, without one only if it starts along the track',
    docs: 'shared/py/fingers.py (the sensors)',
    page: () => html('body{margin:0;touch-action:none}input{position:absolute;left:0;margin:0;width:400px;height:60px}#a{top:20px}#b{top:120px}#a,#b{transform:rotate(0deg)}#c{top:220px}',
      ['a', 'b', 'c'].map(i => `<input type=range id=${i} min=0 max=1 step=any>`).join('')),
    act: async (p, T, F) => {
      const v = async () => { await p.waitForTimeout(60); return p.evaluate(() => [a, b, c].map(e => Math.round(e.value * 400))); };
      await F.down(0, [100, 50]); const land = await v(); await F.down(1, [200, 150]); await F.to(0, [300, 600]); const out = await v();
      await F.to(1, [120, 700]); const other = await v(); await F.lift(0); await F.to(1, [280, 30]); const left = await v(); await F.lift(1);
      await F.down(0, [100, 250]); const plain = await v(); await F.to(0, [300, 600]); const stays = await v(); await F.lift(0);
      return { land, out, other, left, plain, stays };
    },
    read: () => ({}),
    judge: r => { const at = (v, x) => Math.abs(v - x) < 12;
      return { control: at(r.land[0], 100) && at(r.plain[2], 100), holds: at(r.out[0], 300) && at(r.out[1], 200) && at(r.other[0], 300) && at(r.other[1], 120) && at(r.left[0], 300) && at(r.left[1], 280) && at(r.stays[2], 100),
        note: `values x 400: landed at 100 ${r.land[0]}; at 300, 550 px under it ${r.out[0]}, the other at 200 ${r.out[1]}; the other at 120 ${r.other[1]}, at 280 with the first lifted ${r.left[1]}; not rotated: landed at 100 ${r.plain[2]}, at 300, 350 px under it ${r.stays[2]}` }; },
  },
  {
    id: 'touch-layout-hit', kind: 'fact', ctx: 'touch',
    claim: "two fingers that land in one frame are looked up one after the other, with a layout between: the second finds what the first one's slider moved (a box anchored to its thumb)",
    docs: 'shared/py/fingers.py (a stack: several fingers on one area)',
    page: () => html('body{margin:0;touch-action:none}#a{position:absolute;left:0;top:0;margin:0;width:400px;height:100px;-webkit-appearance:none;appearance:none}' +
      '#a::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;width:20px;height:20px;anchor-name:--t}' +
      '#c{position:absolute;top:0;width:400px;height:100px;left:clamp(-400px,(anchor(--t left) - 20px) * 1000,0px)}',
      '<input type=range id=a min=0 max=1 step=any value=0><div id=c></div>'),
    act: async (p, T, F) => {
      await p.evaluate(() => { window.EV = []; addEventListener('touchstart', e => EV.push([e.changedTouches[0].target.id, e.timeStamp, performance.now()])); });
      const pair = async busy => { await p.evaluate(b => { EV.length = 0; a.value = 0; if (b) setTimeout(() => { const t = performance.now(); while (performance.now() - t < 150); }, 0); }, busy);
        if (!busy) await p.waitForTimeout(60);
        if (busy) await Promise.all([F.down(0, [200, 50]), F.down(1, [220, 50])]); else { await F.down(0, [200, 50]); await p.waitForTimeout(60); await F.down(1, [220, 50]); }
        await p.waitForTimeout(60); const e = await p.evaluate(() => EV); await F.lift(0); await F.lift(1); await p.waitForTimeout(60); return { on: e.map(q => q[0]).join(' '), ms: e.length > 1 ? e[1][2] - e[0][2] : NaN }; };
      return { slow: await pair(false), quick: await pair(true) };
    },
    read: () => ({}),
    judge: r => ({ control: r.slow.on === 'a c', holds: r.quick.on === 'a c',
      note: `60 ms apart they are on ${r.slow.on}; ${r.quick.ms.toFixed(1)} ms apart, the page busy as they land, on ${r.quick.on}` }),
  },
  // served over HTTP (probe.http: path -> [content type, body]; the page is `index.html`): stylesheet MIME checks don't
  // apply to file: URLs, and responsive iframes need a child document from the same server
  {
    id: 'quirks-lax-css', kind: 'fact',
    claim: 'a quirks-mode page applies a same-origin stylesheet served with any Content-Type (JSON, text/plain); a standards-mode page only text/css or none',
    docs: 'js-minus-js docs/ENGINE_NOTES.md 50 (the NET modem reads the gateway\'s answers, served as application/json)',
    http: {
      'index.html': ['text/html', '<!doctype html><iframe id=q src=q.html></iframe><iframe id=s src=s.html></iframe>'],
      'q.html': ['text/html', '<link rel=stylesheet href=j.json><link rel=stylesheet href=c.css><i id=j></i><i id=c></i>'],
      's.html': ['text/html', '<!doctype html><link rel=stylesheet href=j.json><link rel=stylesheet href=c.css><i id=j></i><i id=c></i>'],
      'j.json': ['application/json', '#j{--o:1}'], 'c.css': ['text/css', '#c{--o:1}'],
    },
    read: () => Object.fromEntries(['q', 's'].flatMap(f => { const d = document.getElementById(f).contentDocument;
      return ['j', 'c'].map(i => [f + i, getComputedStyle(d.getElementById(i)).getPropertyValue('--o').trim()]); })),
    judge: r => ({ control: r.qc === '1' && r.sc === '1', holds: r.qj === '1' && r.sj === '',
      note: `text/css applies in quirks / standards: ${r.qc === '1'} / ${r.sc === '1'}; application/json: ${r.qj === '1'} / ${r.sj === '1'}` }),
  },
  {
    id: 'responsive-iframe', kind: 'fact', flags: ['--enable-blink-features=ResponsiveIframes'],
    claim: 'responsive iframes (on by default from 154; a flag in 153): frame-sizing: content-height sizes the iframe to an opted-in child\'s content height, but no lower than the iframe\'s height when the child loaded',
    docs: 'js-minus-js docs/ENGINE_NOTES.md 51-52, 57 (the first NET modem; a data: child\'s return channel)',
    http: {
      'index.html': ['text/html', '<!doctype html><style>iframe{border:0;width:50px;frame-sizing:content-height}</style>' +
        '<iframe id=t loading=lazy src="c.html?h=345"></iframe><iframe id=s loading=lazy src="c.html?h=40"></iframe><iframe id=n src="n.html"></iframe>'],
      // (lazy: a child whose load fires before the page's first layout reports 0 px, crbug 575887314; bugs/README.md)
      // 153 reads the meta's content as the allowed origins, 155+ as allow-origins=…: one of the two opts in
      'c.html': ['text/html', q => `<meta name=responsive-embedded-sizing content="*"><meta name=responsive-embedded-sizing content="allow-origins=*">` +
        `<style>html,body{margin:0}</style><div style="height:${q.get('h')}px"></div>`],
      'n.html': ['text/html', '<style>html,body{margin:0}</style><div style="height:345px"></div>'],
    },
    wait: 1500,      // (the height is reported at DOMContentLoaded and at load; read after both)
    read: () => Object.fromEntries(['t', 's', 'n'].map(i => [i, document.getElementById(i).getBoundingClientRect().height])),
    judge: r => ({ control: r.n === 150, holds: r.t === 345 && r.s === 150,
      note: `content 345 px: ${r.t}; content 40 px (in a 150 px iframe): ${r.s}; not opted in: ${r.n} (150 = default)` }),
  },
  {
    id: 'fragment-scroll', kind: 'fact',
    claim: 'a same-origin child navigated to #t scrolls the page\'s overflow: hidden box around it to bring #t into view, in both directions, on both axes (through an overflow: clip box)',
    docs: 'js-minus-js docs/ENGINE_NOTES.md 56 (the NET modem\'s answers are that scrollLeft and scrollTop)',
    http: {
      'index.html': ['text/html', '<!doctype html><style>.s{width:100px;height:1px;overflow:hidden}iframe{display:block;border:0;width:5000px;height:1px}' +
        '.s2{width:100px;height:100px;overflow:hidden}.k{width:5000px;height:5000px;overflow:clip}.k iframe{height:6000px}</style>' +
        '<div class=s id=a><iframe src="c.html?w=345#t"></iframe></div><div class=s id=b><iframe src="c.html?w=2000#t"></iframe></div>' +
        '<div class=s id=n><iframe src="c.html?w=345"></iframe></div><div class=s2 id=xy><div class=k><iframe src="d.html#t"></iframe></div></div>'],
      'c.html': ['text/html', q => `<style>html,body{margin:0;overflow:hidden}body{white-space:nowrap;font-size:0;height:1px}span{display:inline-block;height:1px}</style>` +
        `<span style="width:${q.get('w')}px"></span><span id=t style="width:100px"></span>`],
      'd.html': ['text/html', '<!doctype html><style>html,body{margin:0;overflow:hidden}#t{position:absolute;left:345px;top:678px;width:100px;height:100px}</style><div id=t></div>'],
    },
    wait: 1000,
    read: () => ({ ...Object.fromEntries(['a', 'b', 'n'].map(i => [i, document.getElementById(i).scrollLeft])),
      xy: [document.getElementById('xy').scrollLeft, document.getElementById('xy').scrollTop] }),
    judge: r => ({ control: r.n === 0, holds: r.a === 345 && r.b === 2000 && r.xy[0] === 345 && r.xy[1] === 678,
      note: `#t after 345 px: scrollLeft ${r.a}; after 2000 px: ${r.b}; no fragment: ${r.n}; #t at 345, 678: ${r.xy}` }),
  },
  // served by the browser itself (probe.devtools: files in a temp dir that Chrome's DevTools server serves at /devtools/,
  // with Chrome's log among them; the probe goes to each of `visit` in turn, then reads the last)
  {
    id: 'devtools-log-css', kind: 'fact',
    claim: 'with --remote-debugging-port, --custom-devtools-frontend=file://DIR/ and --log-file=DIR/log.css, Chrome serves DIR at /devtools/ and logs, raw, the name of a requested file whose type it doesn\'t know and a console message\'s source URL: the log becomes a stylesheet anyone can write by requesting a URL',
    docs: 'js-minus-js net/nodecss/README.md (node.css: the log is the server\'s store); ENGINE_NOTES 92-94; forwarding: 97-99, exercised by make l5-nodecss',
    devtools: {
      // a CSP violation logs its document's URL, whose query opens the block; the request's name declares --w
      's.html': '<!doctype html><meta http-equiv="Content-Security-Policy" content="img-src \'self\'"><style>i{position:absolute;width:1px;height:1px;background-image:url(data:,)}</style><i></i>',
      'w.html': '<!doctype html><style>i{position:absolute;width:1px;height:1px;background-image:url("./\')];--w:7;.q")}</style><i></i>',
      'r.html': '<!doctype html><style>@import url(log.css);@property --w{syntax:"<integer>";inherits:true;initial-value:0}</style><i id=r></i>',
      'x.svg': '<svg xmlns="http://www.w3.org/2000/svg" width="5" height="5"/>',
    },
    visit: ['s.html?}{}html{', 'w.html', 'r.html'],
    read: async () => ({ w: prop('r', '--w'), svg: (await fetch('x.svg')).headers.get('content-type'), title: document.querySelector('#r') !== null }),
    judge: r => ({ control: r.title && r.svg === 'image/svg+xml', holds: r.w === '7',
      note: `DIR served (x.svg as ${r.svg}); a page importing the log reads --w: ${r.w} (7: the request's name declared it)` }),
  },
  {
    id: 'var-ident', kind: 'watch',
    claim: 'var(ident("--m" var(--k))) (dynamic property names) is not supported',
    docs: 'unsupported in 141 and 153; it would give both projects dynamic indexing',
    page: () => html(N({ name: 'op', syntax: '<number>', init: -99 }), '<i id=x style=\'--pc:3;--m3:13;--op:var(ident("--m" var(--pc)))\'></i><i id=y style="--m3:13;--op:var(--m3)"></i>'),
    read: () => ({ ident: +prop('x', '--op'), plain: +prop('y', '--op') }),
    judge: r => ({ control: r.plain === 13, holds: r.ident !== 13, note: `var(ident(…)) reads ${r.ident} (13 if supported)` }),
  },
];

// touch probes run on a touch-emulated phone viewport and drive touches through CDP (act(page, one finger, several fingers))
const { PHONE: TOUCH_CTX, fingers } = require('../shared/js/touch.js');
async function runProbe(B, b, dir, P) {
  const ctx = P.ctx === 'touch' ? await b.newContext(TOUCH_CTX) : null;
  const p = ctx ? await ctx.newPage() : await b.newPage({ viewport: { width: 1000, height: 800 } });
  await p.addInitScript(`window.prop = ${prop.toString()}`);   // the reads' helper (harness only: the probe pages have no script)
  try {
    let r;
    if (P.http) {
      const srv = require('http').createServer((req, res) => {
        const u = new URL(req.url, 'http://x'), [type, body] = P.http[u.pathname.slice(1)] || ['text/plain', null];
        res.writeHead(body === null ? 404 : 200, { 'Content-Type': type, 'Cache-Control': 'no-store' });
        res.end(typeof body === 'function' ? body(u.searchParams) : body || '');
      });
      await new Promise(ok => srv.listen(0, '127.0.0.1', ok));
      try { await p.goto(`http://127.0.0.1:${srv.address().port}/index.html`); await p.waitForTimeout(P.wait || 300); r = await p.evaluate(P.read); }
      finally { srv.close(); }
    } else if (P.devtools) {
      const d = fs.mkdtempSync(path.join(dir, 'dt-'));
      for (const [f, s] of Object.entries(P.devtools)) fs.writeFileSync(path.join(d, f), s);
      const port = await new Promise(ok => { const s = require('net').createServer().listen(0, '127.0.0.1', () => { const n = s.address().port; s.close(() => ok(n)); }); });
      const db = await B.launch({ extraArgs: [`--remote-debugging-port=${port}`, `--custom-devtools-frontend=file://${d}/`,
        '--enable-logging', `--log-file=${d}/log.css`, '--log-level=0'] });
      try {
        const q = await db.newPage();
        await q.addInitScript(`window.prop = ${prop.toString()}`);
        for (const v of P.visit) { await q.goto(`http://127.0.0.1:${port}/devtools/${v}`); await q.waitForTimeout(300); }
        r = await q.evaluate(P.read);
      } finally { await db.close(); }
    } else if (P.pages) {
      r = {};
      for (const [ext, src] of Object.entries(P.pages())) {
        const f = path.join(dir, `${P.id}.${ext}`); fs.writeFileSync(f, src);
        await p.goto(require('url').pathToFileURL(f).href); await p.waitForTimeout(P.wait || 100);
        r[ext] = await p.evaluate(P.read);
      }
    } else {
      const f = path.join(dir, `${P.id}.html`); fs.writeFileSync(f, P.page());
      await p.goto(require('url').pathToFileURL(f).href); await p.waitForTimeout(P.wait || 100);
      r = await p.evaluate(P.read);
      if (P.act) {
        const c = await p.context().newCDPSession(p);
        const F = fingers(c), T = F.one;
        Object.assign(r, await P.act(p, T, F));
      }
    }
    const j = P.judge(r);
    const status = !j.control ? 'BROKEN' : P.kind === 'watch' ? (j.holds ? 'WATCH' : 'WATCH-CHANGED') : j.holds ? 'PASS' : 'FAIL';
    return { status, ...j };
  } catch (e) {
    return { status: 'BROKEN', note: String(e).split('\n')[0] };
  } finally { await p.close(); if (ctx) await ctx.close(); }
}

async function main(argv) {
  let profiles = ['physics', 'fontcpu']; const only = [];
  for (let i = 0; i < argv.length; i++) { if (argv[i] === '--profile') { const v = argv[++i]; profiles = v === 'both' ? profiles : [v]; } else only.push(argv[i]); }
  const probes = PROBES.filter(P => !only.length || only.includes(P.id));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'engine-check-'));
  try {
    for (const name of profiles) {
      const B = profile(name); const b = await B.launch();
      console.log(`== ${name} profile (${B.args.join(' ')}): ${b.version()}`);
      for (const P of probes) {
        const fb = P.flags && await B.launch({ extraArgs: P.flags });     // a probe with flags gets its own browser
        const r = await runProbe(B, fb || b, dir, P); if (fb) await fb.close();
        const id = `${name}/${P.id}`;
        if (P.kind === 'watch' && r.status !== 'BROKEN') console.log(`${r.status} ${id}: ${P.claim}`);
        else V.ok(id, r.status === 'PASS', (r.status === 'BROKEN' ? 'BROKEN (the control failed): ' : '') + P.claim);
        console.log(`    ${r.note}`);
      }
      await b.close();
    }
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
  V.done();
}

if (require.main === module) main(process.argv.slice(2)).catch(V.crash);
module.exports = { PROBES };
