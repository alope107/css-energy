// show.js page [timeline.json]: the presentation page (make show, src/show.py) from the start to the controls, pass/fail.
// Before the button: nothing on the page but the button and the tray (no stray text, no HUD), at the tray's size and
// the start camera's perspective; a drag moves a body; the tray's walls hold a body dragged at them. Then the button,
// and each step checked at its time in the timeline (on the page's animation clock, from the click): the room grown
// (and the engine's walls with it), the outline fading as a 3D box (opacity on its faces, never on the preserve-3d
// group: that flattened it into the middle of the room), the camera at the player's eye after the swoop, the walls
// up, the wipe done, the logo's story playing on the card and the card gone after, the controls unlocked and the target
// letting the pointer go, a walk, and every platform risen (in physics time).
// ~50 s, real time: run it alone (../shared/README.md#parallel-runs). `make show-check` runs it when the page changed.
const fs = require('fs'), path = require('path');
const L = require('./lib.js');
const V = require('../../shared/js/verdict.js')();

const strip = v => Array.isArray(v) ? v.map(strip) : v && typeof v === 'object'
  ? Object.fromEntries(Object.entries(v).filter(([k]) => !k.startsWith('_')).map(([k, x]) => [k, strip(x)])) : v;

async function main() {
  const [page, tlPath = path.join(__dirname, '..', 'timeline.json')] = process.argv.slice(2);
  if (!page) throw new Error('usage: node tools/show.js out/show.html [timeline.json]');
  const TL = strip(JSON.parse(fs.readFileSync(tlPath, 'utf8')));
  const sk = TL.start_at || 0, T = TL.times;
  const at = s => s - sk;     // (a time in the timeline, after the click, as the page plays it)
  const t = await L.open(page), p = t.p;
  const css = (sel, prop, pseudo) => p.evaluate(([s, k, ps]) => { const e = document.querySelector(s); return e ? getComputedStyle(e, ps || null).getPropertyValue(k).trim() : null; }, [sel, prop, pseudo]);
  const num = async (sel, prop) => parseFloat(await css(sel, prop));
  await p.waitForTimeout(2500);

  // ---- before the button ---------------------------------------------------------------------------------------
  // what a viewer sees: elements with their own text, shown (no display: none, visible, opacity through every ancestor
  // above 0.05), on the screen, outside the button
  const stray = await p.evaluate(() => {
    const out = [], W = innerWidth, H = innerHeight;
    for (const e of document.querySelectorAll('body *')) {
      if (e.closest('.gob, script, style, title') || !e.getClientRects().length) continue;
      const own = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join(' ').trim();
      if (!own) continue;
      const cs = getComputedStyle(e);
      if (cs.visibility !== 'visible') continue;
      let o = 1;
      for (let a = e; a && a.nodeType === 1; a = a.parentElement) o *= +getComputedStyle(a).opacity;
      if (o < 0.05) continue;
      const r = e.getBoundingClientRect();
      if (r.right <= 0 || r.bottom <= 0 || r.left >= W || r.top >= H || r.width * r.height < 4) continue;
      out.push(`${e.tagName.toLowerCase()}.${[...e.classList].join('.')} "${own.slice(0, 30)}"`);
    }
    return out;
  });
  const persp0 = await num('.view', 'perspective'), rx0 = await num('.view', '--rx');
  V.ok('start', !stray.length && rx0 === 0 && Math.abs(persp0 - TL.start_camera.focal) < 1,
       `text shown besides the button: ${stray.length ? stray.join(', ') : 'none'}; --rx ${rx0}; perspective ${persp0} px (start_camera.focal ${TL.start_camera.focal})`);

  // a drag: press on a body (its drawn box's centre, a sphere's disc: a textured ball's rings show only while held), move, let go
  const centre = i => p.evaluate(i => {
    const rs = [...document.querySelectorAll(`.cam>.bodies>.w${i}>.bd, .cam>.bodies>.w${i}>.bd *, .cam>.discs>.d${i}>.disc`)].map(e => e.getBoundingClientRect()).filter(b => b.width > 0);
    if (!rs.length) return null;
    const x0 = Math.min(...rs.map(b => b.left)), x1 = Math.max(...rs.map(b => b.right)), y0 = Math.min(...rs.map(b => b.top)), y1 = Math.max(...rs.map(b => b.bottom));
    return [(x0 + x1) / 2, (y0 + y1) / 2];
  }, i);
  const drag = async (i, dx, dy) => {      // (dx null: to the window's left edge; the pointer must stay on the page)
    const c = await centre(i);
    if (!c) return null;
    if (dx === null) dx = 12 - c[0];
    await p.mouse.move(c[0], c[1]); await p.waitForTimeout(100); await p.mouse.down(); await p.waitForTimeout(300);
    for (let k = 1; k <= 30; k++) { await p.mouse.move(c[0] + dx * k / 30, c[1] + dy * k / 30); await p.waitForTimeout(40); }
    await L.waitPhys(t, 1.2);
    const held = await L.state(p, [`X${i}`, `Z${i}`]);
    await p.mouse.up(); await L.waitPhys(t, 1.5);
    return held;
  };
  const bodies = t.info.bodies;
  const ball = bodies.findIndex((b, i) => i > 0 && b.k === 'sph');
  // (the biggest box: the likeliest to stand alone, not under another body that would take the press)
  const box = bodies.reduce((m, b, i) => b.k === 'box' && (m < 0 || b.h[0] * b.h[1] * b.h[2] > bodies[m].h.reduce((x, y) => x * y)) ? i : m, -1);
  const b0 = await L.state(p, [`X${ball}`, `Z${ball}`]);
  const held = await drag(ball, -150, -30);
  const moved = held && Math.hypot(held[`X${ball}`] - b0[`X${ball}`], held[`Z${ball}`] - b0[`Z${ball}`]);
  V.ok('drag', held && moved > 60, held ? `body ${ball} moved ${moved.toFixed(1)} while held (from ${b0[`X${ball}`].toFixed(0)},${b0[`Z${ball}`].toFixed(0)})` : `body ${ball} isn't drawn`);
  // the tray's walls (the engine's, at tray.width / 2): a body dragged far past one stays inside
  const wx = TL.tray.width / 2, wz = TL.tray.depth / 2;
  const far = await drag(box, null, 0);
  const inside = far && Math.abs(far[`X${box}`]) < wx && Math.abs(far[`Z${box}`]) < wz;
  V.ok('tray', inside && Math.abs(far[`X${box}`]) > wx - 120,
       far ? `body ${box} dragged at the wall held at ${far[`X${box}`].toFixed(1)},${far[`Z${box}`].toFixed(1)} (walls at ±${wx}, ±${wz})` : `body ${box} isn't drawn`);

  // ---- the button, then each step at its time ------------------------------------------------------------------
  await p.click('.gob');
  const clickAt = await p.evaluate(() => new Promise(res => { let n = 0;
    const f = () => { const a = document.querySelector('.look').getAnimations().find(a => a.animationName === 'scam');
      if (a && a.startTime !== null) res(a.startTime); else if (++n > 300) res(null); else requestAnimationFrame(f); };
    f(); }));
  if (clickAt === null) { V.ok('button', false, 'no transition started on the click'); return; }
  const until = s => p.evaluate(ms => new Promise(res => { const f = () => document.timeline.currentTime >= ms ? res() : requestAnimationFrame(f); f(); }), clickAt + s * 1000);
  const steps = [];
  const step = (s, fn) => steps.push([s, fn]);

  step(at((T.grow[0] + T.grow[1]) / 2), async () => {
    const rx = await num('.view', '--rx');
    V.ok('growing', rx > 0.02 && rx < 0.98, `--rx ${rx.toFixed(3)} halfway through times.grow`);
  });
  step(at(T.grow[1]) + 0.3, async () => {
    const rx = await num('.view', '--rx'), pe = await num('.view', 'perspective'), w = await num('.wf>.f5', 'width');
    V.ok('grown', rx === 1 && Math.abs(pe - 560) < 1 && Math.abs(w - 1120) < 2, `--rx ${rx}, perspective ${pe} px (the game's 560), the outline's back face ${w} px wide (the room's 1120)`);
  });
  step(at((T.outline_fade[0] + T.outline_fade[1]) / 2), async () => {
    const g = await css('.wf', 'opacity'), ts = await css('.wf', 'transform-style'), f = +(await css('.wf>.f5', 'opacity'));
    V.ok('outline', g === '1' && ts === 'preserve-3d' && f > 0.02 && f < 0.98, `fading: its faces' opacity ${f.toFixed(2)}, the group's ${g} (${ts}: anything below 1 would flatten it)`);
  });
  step(at(T.swoop[1]) + 0.3, async () => {
    const v = await p.evaluate(() => { const s = getComputedStyle(document.querySelector('.cam')); return ['--vex', '--vey', '--vez', '--ex', '--ey', '--ez', '--cpk', '--cek'].map(k => parseFloat(s.getPropertyValue(k))); });
    const d = Math.hypot(v[0] - v[3], v[1] - v[4], v[2] - v[5]);
    V.ok('swoop', d < 5 && v[6] === 1 && v[7] === 1, `the camera ${d.toFixed(1)} from the player's eye (${v.slice(3, 6).map(x => x.toFixed(0))}) after times.swoop`);
  });
  step(at(T.walls[1]) + 0.3, async () => {
    const h = await p.evaluate(() => { const s = getComputedStyle(document.querySelector('.look')); return [3, 4, 5, 6].map(k => parseFloat(s.getPropertyValue('--wh' + k))); });
    V.ok('walls', h.every(x => x === 1), `the walls' heights ${h.join(', ')} after times.walls`);
  });
  step(at(T.wipe[1]) + 0.3, async () => {
    const d = await num('.look', '--swd'), c = await css('.cam>.room>.k1', 'content', '::after');
    V.ok('wipe', d === 1 && c === 'none', `--swd ${d}; the floor's untextured overlay ${c === 'none' ? 'gone' : c}`);
  });
  const k0 = at(T.logo[0]), fadeAt = Math.min(TL.logo.fade_at, T.logo[1] - T.logo[0]);
  let pose0 = null;
  step(k0 + 0.3, async () => { pose0 = await css('.card .lgl', 'transform'); });
  step(k0 + Math.min(1.5, fadeAt), async () => {
    const o = +(await css('.card', 'opacity')), an = await css('.card .lgl', 'animation-name'), pose = await css('.card .lgl', 'transform');
    V.ok('logo', o > 0.9 && /^lg/.test(an) && pose !== pose0, `the card's opacity ${o.toFixed(2)}, its letters' animation ${an}, a letter ${pose !== pose0 ? 'moving' : 'not moving (' + pose + ')'}`);
  });
  step(at(T.logo[1]) + 0.2, async () => {
    const o = +(await css('.card', 'opacity')), v = await css('.card', 'visibility');
    V.ok('logo-end', o < 0.02 && v === 'hidden', `after times.logo the card's opacity ${o}, ${v}`);
  });
  step(at(Math.max(T.unlock, T.hud[1])) + 0.8, async () => {
    const lk = await num('.view', '--lk'), done = await num('.view', '--sdone'), tg = await css('.goset>.tgt', 'visibility');
    // the target: hovering it lets the pointer go (the cover and the target gone for good)
    const r = await p.evaluate(() => { const b = document.querySelector('.goset>.tgt').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; });
    await p.mouse.move(r[0], r[1], {steps: 4}); await p.waitForTimeout(400);
    const cover = await css('.goset>.cover', 'display');
    V.ok('unlock', lk === 0 && done === 1 && tg === 'visible' && cover === 'none', `--lk ${lk}, --sdone ${done}, the target ${tg}; after hovering it the cover's display ${cover}`);
    const focus = await p.evaluate(() => document.activeElement && document.activeElement.id);
    const z0 = (await L.state(p, ['Z0'])).Z0;
    await L.hold(t, 'ArrowUp', 900);
    await L.waitPhys(t, 0.5);
    const z1 = (await L.state(p, ['Z0'])).Z0;
    V.ok('play', z0 - z1 > 30, `the up arrow walked the player ${(z0 - z1).toFixed(1)} forward (focus on #${focus})`);
  });
  steps.sort((a, b) => a[0] - b[0]);
  for (const [s, fn] of steps) { await until(Math.max(0, s)); await fn(); }

  // every platform up (the engine raises them in physics time: wait in physics time)
  const n = await p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); let k = 0; while (s.getPropertyValue('--PD' + k).trim() !== '') k++; return k; });
  const names = Array.from({length: n}, (_, k) => `PD${k}`);
  const up = n && await L.until(t, async () => { const s = await L.state(p, names); return Object.values(s).every(v => v < 0.1) && s; }, 3 * TL.platforms.rise_seconds + 5);
  const last = up || (n ? await L.state(p, names) : {});
  V.ok('platforms', n > 0 && !!up, n ? `${n} platforms, still lowered by ${Object.values(last).map(v => v.toFixed(1)).join(', ')}` : 'no PD registers on the page');
  await t.b.close();
}

main().then(V.done, V.crash);
