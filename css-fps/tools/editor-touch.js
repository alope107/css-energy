// editor-touch.js: the level editor on a phone, pass/fail, with real taps (~40 s):
//   node tools/editor-touch.js [out/editor.html]
// Touch has no drags (a moving finger gives no :active or :hover), so on a touch screen the editor is tap, then tap:
// a piece (in the room or by name under Pick), then where it goes. Checked on a phone held upright and sideways: the
// layout (nothing off screen, the room inside its pane, the Level CSS behind its toggle, its state kept while hidden),
// a ball onto the floor and onto a block top, a cube, portals onto the floor and a wall, a block moved, the steppers (sizes, position), a body removed and added,
// a palette tap adding a block, Done (then a tap moves nothing), Remove, the facing; and the copy still parses.
// CDP touch events go through Chromium's gesture recognizer, as a phone's do (../shared/js/touch.js).
const B = require('../../shared/js/browser.js').profile('physics');
const V = require('../../shared/js/verdict.js')();
const {PHONE, PHONE_LANDSCAPE, fingers} = require('../../shared/js/touch.js');
const PAGE = process.argv[2] || 'out/editor.html';
const sleep = ms => new Promise(r => setTimeout(r, ms));

// the Level CSS as shown: hidden digit spans (display:none) left out. Not innerText: the panel is hidden
// (visibility) on a phone until its toggle is on
const panel = () => {
  const walk = e => [...e.childNodes].map(c => c.nodeType === 3 ? c.data : (c.nodeType === 1 && getComputedStyle(c).display !== 'none' ? walk(c) : '')).join('');
  return walk(document.querySelector('pre'));
};
const parse = t => {
  const out = {blocks: [], bodies: [], portals: [], yaw: null};
  for (const [, kind, decls] of t.replace(/\/\*[^]*?\*\//g, '').matchAll(/lv-(room|block|body|portal)[\w.#-]*\s*\{([^}]*)\}/g)) {
    const o = {};
    for (const [, k, v] of decls.matchAll(/--([\w-]+)\s*:\s*([^;]*);/g))
      o[k] = /^-?[\d.]+( -?[\d.]+)*$/.test(v.trim()) ? (v.trim().includes(' ') ? v.trim().split(/\s+/).map(Number) : +v) : v.trim().replace(/^"|"$/g, '');
    if (kind === 'room') out.yaw = o.yaw;
    else if (kind === 'block') out.blocks.push(Object.assign({name: o.name, min: o.min, max: o.max}, o.portal ? {portal: true} : {}));
    else if (kind === 'body') out.bodies.push(o);
    else out.portals.push({surface: o.surface, at: o.at});
  }
  return out;
};
const cellAt = (c, r) => [-540 + 40 * c, -540 + 40 * r];       // a floor cell's middle (x, z)

async function run(b, phone, name) {
  const p = await B.open(b, PAGE, phone);
  await sleep(500);
  const F = fingers(await p.context().newCDPSession(p));
  const J = async () => parse(await p.evaluate(panel));
  const sel = () => p.evaluate(() => +getComputedStyle(document.querySelector('.stp')).getPropertyValue('--Dsel'));
  const tapAt = async pt => { await F.down(0, pt); await sleep(40); await F.lift(0); await sleep(250); };
  // a visible point of the element (its middle, else a few others): what a finger can tap
  const spot = sel_ => p.$eval(sel_, e => {
    e.scrollIntoView({block: 'nearest'});           // (as a user scrolls the inspector to it)
    const q = e.getBoundingClientRect();
    for (const [u, v] of [[.5, .5], [.3, .3], [.7, .3], [.3, .7], [.7, .7]]) {
      const x = q.x + q.width * u, y = q.y + q.height * v, h = document.elementFromPoint(x, y);
      if (h && (h === e || e.contains(h))) return [x, y];
    }
    return null;
  });
  const tap = async (s, label) => { const pt = await spot(s); if (!pt) throw new Error(`${label || s}: not visible`); await tapAt(pt); };
  const ok = (n, c, d) => V.ok(`${name}: ${n}`, c, d);
  const step = async (n, f) => { try { await f(); } catch (e) { ok(n, false, e.message); } };

  // layout: nothing off screen; the room inside its pane; the palette, inspector, and Pick reachable; the panel hidden
  await step('layout', async () => {
    const L = await p.evaluate(() => {
      const r = s => { const q = document.querySelector(s).getBoundingClientRect(); return [q.left, q.top, q.right, q.bottom].map(Math.round); };
      const room = [...document.querySelectorAll('.fl,.w3,.w4,.w5,.w6')].map(e => e.getBoundingClientRect());
      const bb = [Math.min(...room.map(q => q.left)), Math.min(...room.map(q => q.top)), Math.max(...room.map(q => q.right)), Math.max(...room.map(q => q.bottom))].map(Math.round);
      return {W: innerWidth, H: innerHeight, sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight,
              vp: r('.vp'), pal: r('.pal'), side: r('.side'), room: bb, pick: getComputedStyle(document.querySelector('.pick')).display,
              out: getComputedStyle(document.getElementById('out')).visibility, kn: getComputedStyle(document.querySelector('.kn')).display};
    });
    const inside = (a, o, m = 2) => a[0] >= o[0] - m && a[1] >= o[1] - m && a[2] <= o[2] + m && a[3] <= o[3] + m;
    const scr = [0, 0, L.W, L.H];
    ok('layout', L.sw <= L.W && L.sh <= L.H && inside(L.vp, scr) && inside(L.pal, scr) && inside(L.side, scr) && inside(L.room, L.vp)
       && L.pick === 'flex' && L.out === 'hidden' && L.kn === 'none', JSON.stringify(L));
  });
  let j = await J();
  ok('start', j.blocks.length === 4 && j.bodies.length === 8 && j.portals.length === 2, `${j.blocks.length} blocks, ${j.bodies.length} bodies`);

  // a ball: tapped in the room (selected), then a floor cell
  await step('ball to the floor', async () => {
    await tap('.ob3.q5 .ball', 'ball 5'); const s = await sel();
    await tap('.fl .r20 .c20'); j = await J(); const at = j.bodies[5].at, [x, z] = cellAt(20, 20);
    ok('ball to the floor', s === 106 && at[0] === x && at[2] === z && at[1] === 22, `selected ${s}, at ${JSON.stringify(at)}`);
  });
  // still selected: onto block 4's top (a platform at 140..160 up), where a cell of it shows
  await step('ball onto a block top', async () => {
    let pt = null;
    for (const [r, c] of [[0, 1], [1, 0], [1, 1], [0, 0]]) if ((pt = await spot(`.b3 .tp .r${r} .c${c}`))) break;
    if (!pt) throw new Error('no cell of the top visible');
    await tapAt(pt); j = await J(); const at = j.bodies[5].at;
    ok('ball onto a block top', at[1] === 182, JSON.stringify(at));
  });
  // a cube by name (Pick), then the floor; a tap on the floor doesn't deselect
  await step('cube by name', async () => {
    await tap('.pick .cko.q3'); await tap('.fl .r4 .c12'); j = await J(); const at = j.bodies[3].at, [x, z] = cellAt(12, 4);
    ok('cube by name', at[0] === x && at[2] === z && at[1] === 25 && await sel() === 104, JSON.stringify(at));
  });
  // portals: A to the floor, then a wall
  await step('portal A to the floor, then a wall', async () => {
    await tap('.pick .ckp.g0'); await tap('.fl .r14 .c8'); j = await J(); const f = JSON.stringify(j.portals[0]);
    await tap('.w3 .r5 .c10'); j = await J(); const w = JSON.stringify(j.portals[0]);
    ok('portal A to the floor, then a wall', f === '{"surface":"floor","at":[-220,0,20]}' && w === '{"surface":"wall-x","at":[-560,220,280]}', `${f} ${w}`);
  });
  // a block: tapped on its side (selected), then a floor cell (its footprint centred there)
  await step('block moved', async () => {
    await tap('.b0 .f.fz', 'step 1'); const s = await sel();
    await tap('.fl .r22 .c6'); j = await J(); const st = j.blocks.find(x => x.name === 'step 1');
    ok('block moved', s === 1 && JSON.stringify(st) === '{"name":"step 1","min":[-400,0,240],"max":[-240,60,400]}', `selected ${s}, ${JSON.stringify(st)}`);
  });
  // steppers: width +1, depth -1, height +2, bottom +1 (each tap sets the value it shows)
  await step('steppers', async () => {
    const tapStep = async (a, dir) => {
      const v = await p.$eval('.stp', (e, a) => +getComputedStyle(e).getPropertyValue('--e' + a), a);
      await tap(`.stp .st${a}.a${v + dir}`, `${a} ${dir > 0 ? '+' : '-'}`);
    };
    await tapStep('w', 1); await tapStep('d', -1); await tapStep('h', 1); await tapStep('h', 1); await tapStep('y', 1);
    j = await J(); const st = j.blocks.find(x => x.name === 'step 1');
    ok('steppers', JSON.stringify(st) === '{"name":"step 1","min":[-400,20,240],"max":[-200,120,360]}', JSON.stringify(st));
  });
  // position steppers: X +1, Z -1 (40 units a step)
  await step('position steppers', async () => {
    const tapStep = async (a, dir) => {
      const v = await p.$eval('.stp', (e, a) => +getComputedStyle(e).getPropertyValue('--e' + a), a);
      await tap(`.stp .st${a}.a${v + dir}`, `${a} ${dir > 0 ? '+' : '-'}`);
    };
    await tapStep('x', 1); await tapStep('z', -1);
    j = await J(); const st = j.blocks.find(x => x.name === 'step 1');
    ok('position steppers', JSON.stringify(st) === '{"name":"step 1","min":[-360,20,200],"max":[-160,120,320]}', JSON.stringify(st));
  });
  // the palette: a tap adds a block in the middle, selected
  await step('palette tap adds a block', async () => {
    const pt = await spot('.tile.tb:nth-of-type(1)') || await p.$eval('.tile.tb', e => { const q = e.getBoundingClientRect(); return [q.x + q.width / 2, q.y + q.height / 2]; });
    await tapAt(pt); j = await J(); const nb = j.blocks.find(x => x.name === 'block 5'); const s = await sel();
    ok('palette tap adds a block', s === 5 && JSON.stringify(nb) === '{"name":"block 5","min":[-40,0,-40],"max":[40,80,40]}', `selected ${s}, ${JSON.stringify(nb)}`);
  });
  // Done: nothing selected, and a floor tap then moves nothing
  await step('done', async () => {
    const j0 = JSON.stringify(await J());
    await tap('.dsl', 'Done'); const s = await sel();
    await tap('.fl .r2 .c25'); const j1 = JSON.stringify(await J());
    ok('Done, then a tap moves nothing', s === 0 && j0 === j1, `selected ${s}`);
  });
  // Remove (the inspector's button)
  await step('remove', async () => {
    await tap('.pick .ckb.s4'); await tap('.is.s4 .rm', 'Remove'); j = await J();
    ok('remove', !j.blocks.find(x => x.name === 'block 5') && await sel() === 0, `${j.blocks.length} blocks`);
  });
  // bodies: Remove, then the Ball tile adds it back in the middle, selected, and a tap moves it
  await step('bodies', async () => {
    const pink = '#ff8fb1', by = j => j.bodies.find(o => o.color === pink);
    await tap('.pick .cko.q6'); await tap('.is.q6 .orm', 'Remove'); j = await J(); const gone = !by(j) && j.bodies.length === 7 && await sel() === 0;
    const pt = await spot('.tile.tl'); if (!pt) throw new Error('Ball tile: not visible');
    await tapAt(pt); j = await J(); const mid = JSON.stringify(by(j)?.at), s = await sel();
    await tap('.fl .r8 .c20'); j = await J(); const at = by(j)?.at || [], [x, z] = cellAt(20, 8);
    ok('bodies', gone && mid === '[20,22,20]' && s === 107 && at[0] === x && at[2] === z && j.bodies.length === 8,
       `removed ${gone}, added at ${mid} (selected ${s}), moved to ${JSON.stringify(at)}`);
  });
  // the facing
  await step('facing', async () => {
    await tap('.pick .cko.q0'); await tap('.cmp .yw2', '→'); j = await J();
    ok('facing', j.yaw === 90, `yaw ${j.yaw}`);
  });
  // the Level CSS: its toggle shows it, with the state (kept while it was hidden); the copy parses
  await step('Level CSS toggle', async () => {
    await tap('.lct', 'Level CSS toggle');
    const v = await p.evaluate(() => getComputedStyle(document.getElementById('out')).visibility);
    const t = await p.$eval('pre', e => e.innerText); const jt = parse(t);
    await tap('.lcx', 'close');
    const v2 = await p.evaluate(() => getComputedStyle(document.getElementById('out')).visibility);
    ok('Level CSS toggle', v === 'visible' && v2 === 'hidden' && jt.yaw === 90 && jt.blocks.length === 4 && JSON.stringify(jt.bodies[3].at) === JSON.stringify(j.bodies[3].at),
       `${v} then ${v2}, yaw ${jt.yaw}`);
  });
  await p.close();
}

(async () => {
  const b = await B.launch();
  try {
    await run(b, PHONE, 'upright');
    await run(b, PHONE_LANDSCAPE, 'sideways');
  } catch (e) { V.ok('harness', false, e.stack); }
  await b.close();
  V.done();
})();
