// editor.js: the level editor (editor/gen.py -> out/editor.html), pass/fail, with real mouse drags (~2 min):
//   node tools/editor.js [out/editor.html]
// Palette drops, the knobs (move, height, footprint, lift), the steppers (sizes, position), a body onto a block top, portals on the floor and a wall,
// portal sides, removing (the bin, the button) and reusing a slot, bodies removed and added (button, palette), the facing, the view turned, clicks that must move
// nothing (in all four views), a latch set back to its start value, the view's turns (90 degrees each, the shorter way
// round); the Level CSS panel (it parses, a click selects all of it, the copy is the same text, src/level.py reads it)
// and its #INI: every value equals the #INI src/gen.py writes for the same level (as the playtest page, RTB: its blocks too).
const B = require('../../shared/js/browser.js').profile('physics');
const V = require('../../shared/js/verdict.js')();
const PAGE = process.argv[2] || 'out/editor.html';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fs = require('fs'), {execSync} = require('child_process');

async function main() {
  const b = await B.launch();
  const p = await B.open(b, PAGE, {viewport: {width: 1500, height: 900}});
  await p.context().grantPermissions(['clipboard-read', 'clipboard-write']).catch(() => {});
  await sleep(500);
  // the panel's level rules (levels/README.md) as {blocks, bodies, portals, yaw}; #INI is skipped, as level.py does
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
  const text = () => p.$eval('pre', e => e.innerText);
  const J = async () => parse(await text());
  const ctr = sel => p.$eval(sel, e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
  const blk = (j, n) => j.blocks.find(x => x.name === n);
  const near = (at, cx, cz) => Math.abs((at[0] + 540) / 40 - cx) <= 1 && Math.abs((at[2] + 540) / 40 - cz) <= 1;
  // press at a, then move to the target (looked up once the drag has started: rulers and grids appear then)
  async function drag(a, target) {
    await p.mouse.move(...a); await p.mouse.down(); await p.mouse.move(a[0] + 3, a[1] + 3); await sleep(60);
    const z = typeof target === 'string' ? await ctr(target) : target;
    for (let s = 1; s <= 10; s++) { await p.mouse.move(a[0] + (z[0] - a[0]) * s / 10, a[1] + (z[1] - a[1]) * s / 10); await sleep(25); }
    await sleep(40); await p.mouse.up(); await sleep(150);
  }
  const click = async sel => { await p.mouse.click(...await ctr(sel)); await sleep(100); };
  const still = async (name, sels) => {           // press and release without moving: nothing may change
    const j0 = await p.$eval('pre', e => e.innerText);
    for (const sel of sels) {
      const pt = await ctr(sel); await p.mouse.move(...pt); await p.mouse.down(); await sleep(60);
      await p.mouse.move(pt[0] + 1, pt[1]); await sleep(60); await p.mouse.up(); await sleep(100);
    }
    V.ok(name, j0 === await p.$eval('pre', e => e.innerText));
  };

  let j = await J();
  V.ok('start', j.blocks.length === 4 && j.bodies.length === 8 && j.portals.length === 2, `${j.blocks.length} blocks, ${j.bodies.length} bodies`);
  await still('clicks move nothing', ['.b1 .f.fz', '.ob3.q0 .ball', '.ob3.q1 .f.t', '.ob3.q5 .ball', '.pt0', '.b3 .f.t']);

  await drag(await ctr('.ph.s4.ty0'), '.fl .r20 .c20');
  j = await J(); let b5 = blk(j, 'block 5');
  V.ok('palette block', JSON.stringify(b5) === '{"name":"block 5","min":[200,0,200],"max":[280,80,280]}', JSON.stringify(b5));
  await drag(await ctr('.b4 .hh'), '.hs9');
  j = await J(); b5 = blk(j, 'block 5'); V.ok('height knob', b5.max[1] === 180, JSON.stringify(b5));
  await drag(await ctr('.b4 .hc'), '.fg .r3 .c5');
  j = await J(); b5 = blk(j, 'block 5'); V.ok('footprint knob', JSON.stringify(b5.max) === '[440,180,360]', JSON.stringify(b5));
  await drag(await ctr('.b4 .hc'), '.fg .r1 .c1');
  j = await J(); b5 = blk(j, 'block 5'); V.ok('footprint knob again', JSON.stringify(b5.max) === '[280,180,280]', JSON.stringify(b5));
  await drag(await ctr('.b4 .hl'), '.hs5');
  j = await J(); b5 = blk(j, 'block 5'); V.ok('lift knob', b5.min[1] === 100 && b5.max[1] === 280, JSON.stringify(b5));
  await click('.b0 .f.fz'); await drag(await ctr('.b0 .hm'), '.fl .r6 .c22');
  j = await J(); let st = blk(j, 'step 1'); V.ok('move knob', st && near([st.min[0] + 60, 0, st.min[2] + 60], 22, 6) && st.min[1] === 0, JSON.stringify(st));
  // the inspector's steppers (step 1 still selected): width +, then height - and back +
  { const ev = async a => +(await p.$eval('.stp', (e, a) => getComputedStyle(e).getPropertyValue('--e' + a), a));
    const w = await ev('w'); await click(`.stp .stw.a${w + 1}`); const s1 = blk(await J(), 'step 1');
    const h = await ev('h'); await click(`.stp .sth.a${h - 1}`); await click(`.stp .sth.a${h}`); const s2 = blk(await J(), 'step 1');
    V.ok('steppers', s1.max[0] - s1.min[0] === 40 * (w + 1) && s2.max[1] === st.max[1] && s1.max[1] === st.max[1], `${JSON.stringify(s1)} ${JSON.stringify(s2)}`);
    await click(`.stp .stw.a${w}`); st = blk(await J(), 'step 1');
    // X: + until the block meets the far wall (then + is gone), and Z - once
    const shown = sel => p.$eval(sel, e => getComputedStyle(e).display !== 'none').catch(() => false);
    let n = 0; for (let x = await ev('x'); n < 30 && await shown(`.stp .stx.a${x + 1}`); x = await ev('x'), n++) await click(`.stp .stx.a${x + 1}`);
    const z = await ev('z'); await click(`.stp .stz.a${z - 1}`); const s3 = blk(await J(), 'step 1');
    V.ok('position steppers', s3.max[0] === 560 && s3.max[0] - s3.min[0] === st.max[0] - st.min[0] && s3.min[2] === st.min[2] - 40 &&
         !(await shown(`.stp .stx.a${await ev('x') + 1}`)), `${n} steps: ${JSON.stringify(s3)}`);
    st = s3; }

  // a body onto a block top: a cell of the island that isn't hidden
  let top = null, cell = null;
  for (const [r, c] of [[0, 1], [1, 0], [0, 0], [1, 1]]) {
    const pts = await p.$eval(`.b3 .tp .r${r} .c${c}`, e => { const q = e.getBoundingClientRect(); return [[.5, .5], [.3, .3], [.7, .3], [.3, .7], [.7, .7]].map(([u, v]) => [q.x + q.width * u, q.y + q.height * v]); });
    // (the top's cells take the pointer only during a drag: the top face shows where they aren't hidden)
    for (const pt of pts) if (await p.evaluate(([x, y]) => !!document.elementFromPoint(x, y).closest('.b3>.f.t'), pt)) { top = pt; cell = [c, r]; break; }
    if (top) break;
  }
  if (top) {
    await drag(await ctr('.ob3.q6 .ball'), top);
    j = await J(); const at = j.bodies[6].at;
    V.ok('ball onto a block top', at[1] === 182 && Math.abs((at[0] + 540) / 40 - (19 + 2 * cell[0])) <= 1 && Math.abs((at[2] + 540) / 40 - (15 + 2 * cell[1])) <= 1, JSON.stringify(at));
  } else V.ok('ball onto a block top', false, 'no cell of the island visible');
  await drag(await ctr('.ob3.q3 .f.t'), '.fl .r1 .c12');    // (under the ledge: its shade)
  j = await J(); V.ok('a cube moved', near(j.bodies[3].at, 12, 1) && j.bodies[3].at[1] === 25, JSON.stringify(j.bodies[3].at));

  await drag(await ctr('.pt0'), '.fl .r14 .c8');
  j = await J(); V.ok('portal A to the floor', JSON.stringify(j.portals[0]) === '{"surface":"floor","at":[-220,0,20]}', JSON.stringify(j.portals[0]));
  await drag(await ctr('.pt1'), '.w3 .r5 .c10');
  j = await J(); V.ok('portal B to wall-x', JSON.stringify(j.portals[1]) === '{"surface":"wall-x","at":[-560,220,280]}', JSON.stringify(j.portals[1]));

  await click('.b1 .f.fz'); await click('.is.s1 .pon');
  j = await J(); V.ok('portal sides on', blk(j, 'block 2').portal === true);
  await click('.is.s1 .poff');
  j = await J(); V.ok('portal sides off (back to its start value)', !blk(j, 'block 2').portal);

  await click('.b4 .f.fz'); await drag(await ctr('.b4 .hm'), '.bin');
  j = await J(); V.ok('the bin removes', !blk(j, 'block 5'), j.blocks.map(x => x.name).join(', '));
  await drag(await ctr('.ph.s4.ty2'), '.fl .r24 .c20');
  j = await J(); const pl = blk(j, 'platform 5'); V.ok('the slot reused', pl && pl.min[1] === 120, JSON.stringify(pl));
  await click('.is.s4 .rm');
  j = await J(); V.ok('the Remove button', !blk(j, 'platform 5'));

  // bodies: the inspector's Remove, the palette's Ball adds it back where it's dropped; a cube dragged onto the
  // palette is removed, and the Cube tile adds it back (bodies are told apart by colour: the list closes up)
  { const pink = '#ff8fb1', red = '#ed6a5a', by = (j, c) => j.bodies.find(o => o.color === c);
    await click('.ob3.q6 .ball'); await click('.is.q6 .orm');
    j = await J(); V.ok('a body removed (Remove)', j.bodies.length === 7 && !by(j, pink), `${j.bodies.length} bodies`);
    await drag(await ctr('.tile.tl'), '.fl .r20 .c6');
    j = await J(); let o = by(j, pink); V.ok('a ball added from the palette', j.bodies.length === 8 && o && near(o.at, 6, 20) && o.at[1] === 22, JSON.stringify(o));
    await drag(await ctr('.ob3.q2 .f.t'), '.tile.tc');
    j = await J(); V.ok('a cube dragged onto the palette is removed', j.bodies.length === 7 && !by(j, red), `${j.bodies.length} bodies`);
    await drag(await ctr('.tile.tc'), '.fl .r10 .c13');
    j = await J(); o = by(j, red); V.ok('a cube added from the palette', j.bodies.length === 8 && o && near(o.at, 13, 10) && o.at[1] === 25, JSON.stringify(o)); }

  await click('.ob3.q0 .ball'); await click('.yw2');
  j = await J(); V.ok('facing 90', j.yaw === 90, j.yaw);
  await click('.yw5'); j = await J(); V.ok('facing -135', j.yaw === -135, j.yaw);
  await click('.yw0'); j = await J(); V.ok('facing back to 0', j.yaw === 0, j.yaw);

  // the view's angle (--rotd on #in) sampled through a turn: the sum of its steps is the turn, +-90 (not 270 the
  // other way round: the wrap from view 3 to view 0)
  const ang = () => p.evaluate(() => { const v = getComputedStyle(document.getElementById('in')).getPropertyValue('--rotd'); return parseFloat(v) * (v.endsWith('rad') ? 180 / Math.PI : 1); });
  const turn = async (from, to) => {
    let prev = await ang(), sum = 0;
    await p.click(`.vt .vr${from}[for=r${to}]`);
    for (let t = 0; t < 30; t++) { await sleep(20); const a = await ang(); sum += ((a - prev + 540) % 360) - 180; prev = a; }
    return sum;
  };
  const turns = [];
  for (let r = 1; r < 4; r++) {
    turns.push(await turn(r - 1, r)); await sleep(100);
    await still(`view ${r}: clicks move nothing`, ['.ob3.q0 .ball', '.ob3.q1 .f.t']);
  }
  await drag(await ctr('.ob3.q0 .ball'), '.fl .r10 .c10');
  j = await J(); V.ok('the player follows the pointer, view turned', near(j.bodies[0].at, 10 + (-1), 10 + 1) || near(j.bodies[0].at, 10, 10), JSON.stringify(j.bodies[0].at));
  turns.push(await turn(3, 0), await turn(0, 3), await turn(3, 2)); turns.push(await turn(2, 3), await turn(3, 0));
  V.ok('each turn of the view is 90 degrees, the shorter way', turns.every((d, i) => Math.abs(d - [90, 90, 90, 90, -90, -90, 90, 90][i]) < 1), turns.map(d => d.toFixed(0)).join(' '));
  await sleep(200);

  await p.click('pre'); await sleep(100);
  const sel = await p.evaluate(() => String(getSelection()));
  await p.keyboard.press('Control+c'); await sleep(100);
  const clip = await p.evaluate(() => navigator.clipboard.readText()).catch(e => 'ERR ' + e.message);
  const cj = parse(clip);
  V.ok('a click selects the Level CSS, the copy is the same text', cj.blocks.length === 4 && cj.bodies.length === 8 && sel.trim() === (await text()).trim() && clip.trim() === sel.trim(), `${clip.length} chars`);

  // the copy as a level file: src/level.py reads it, and its #INI equals the #INI gen.py writes for it (bodies,
  // portals, facing, asleep counters, shade)
  const tmp = `levels/_editor${process.pid}.css`, eng = `/tmp/_editor${process.pid}.json`;
  fs.writeFileSync(tmp, clip);
  let built = '';
  try { execSync(`LEVEL=${tmp} RTB=10 python3 src/gen.py ${eng}`, {stdio: 'pipe'}); built = fs.readFileSync(eng, 'utf8'); } catch (e) { built = 'ERR ' + e.stderr; } finally { fs.unlinkSync(tmp); fs.rmSync(eng, {force: true}); }
  V.ok('the copy builds as levels/<name>.css', !built.startsWith('ERR'), built.startsWith('ERR') ? built.slice(0, 200) : `${built.length >> 10} KB engine`);
  const vals = t => Object.fromEntries([...t.matchAll(/--(i\w+)\s*:\s*([-\d.e]+)/g)].map(m => [m[1], +m[2]]));
  const ini = vals((built.match(/#INI\{([^}]*)\}/) || [, ''])[1]), mine = vals(clip.slice(clip.indexOf('#INI')));
  // (built as the playtest page (RTB): its #INI has every block slot's --iB…; a slot that's off has only on: 0 to match)
  const offSlot = k => { const m = k.match(/^iB(\d+)(?!on$)/); return m && mine[`iB${m[1]}on`] === 0; };
  const off = Object.entries(mine).filter(([k, v]) => offSlot(k) ? false : k in ini ? Math.abs(ini[k] - v) > 1e-3 : !/^iSH/.test(k)).map(([k, v]) => `${k} ${v} (build ${ini[k]})`);
  V.ok('#INI = the build\'s #INI', Object.keys(mine).length > 150 && !off.length, off.length ? off.slice(0, 5).join(', ') : `${Object.keys(mine).length} values`);
  await b.close();
}
main().then(V.done, V.crash);
