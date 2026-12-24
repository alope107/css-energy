// show.js page [timeline.json]: the presentation page (make show, src/show.py) from the start to the controls, pass/fail.
// Before the button: nothing on the page but the button and the tray (no stray text, no HUD), at the tray's size and
// the start camera's perspective; a drag moves a body; the tray's walls hold a body dragged at them. Then the button,
// and each step checked at its time in the timeline (on the page's animation clock, from the click): the room grown
// (and the engine's walls with it), the outline fading as a 3D box (opacity on its faces, never on the preserve-3d
// group: that flattened it into the middle of the room), the camera at the player's eye after the swoop, the walls
// up, the wipe done (no box or ball textured before it, all after), the logo's story playing on the card and the card gone after, the controls unlocked and the target
// letting the pointer go, a walk, and every platform risen (in physics time). The song (timeline.json song): not loaded
// before the click, playing after it under Chrome's desktop autoplay rule (a click needed), and in time with the
// animations (its offset printed: song.lead_in is what makes it up). Times can be song cues ("sax+6"), as timeline.py reads them.
// The show runs on frames the harness issues (lib.js onFrames), the song in real time beside it, to the wipe; in Firefox, or
// with PUMP=0, both on one page in real time (~50 s: alone then, ../shared/README.md#parallel-runs). `make show-check` runs
// it when the page changed.
const fs = require('fs'), path = require('path');
const L = require('./lib.js');
const FRAMES = L.onFrames();
const V = require('../../shared/js/verdict.js')();

const strip = v => Array.isArray(v) ? v.map(strip) : v && typeof v === 'object'
  ? Object.fromEntries(Object.entries(v).filter(([k]) => !k.startsWith('_')).map(([k, x]) => [k, strip(x)])) : v;

// (show: every step but the song; song: that alone)
async function main({show, song}) {
  const [page, tlPath = path.join(__dirname, '..', 'timeline.json')] = process.argv.slice(2);
  if (!page) throw new Error('usage: node tools/show.js out/show.html [timeline.json]');
  const TL = strip(JSON.parse(fs.readFileSync(tlPath, 'utf8')));
  // (a time is seconds or a song cue, "sax+6": timeline.py's rule)
  const cues = (TL.song && TL.song.cues) || {};
  const sec = v => { if (typeof v === 'number') return v;
    const m = /^\s*([A-Za-z_]\w*)\s*(?:([+-])\s*(\d+(?:\.\d*)?|\.\d+))?\s*$/.exec(v);
    if (!m || !(m[1] in cues)) throw new Error(`timeline.json: not seconds or a song cue: ${JSON.stringify(v)}`);
    return cues[m[1]] + (m[2] ? (m[2] === '+' ? 1 : -1) * parseFloat(m[3]) : 0); };
  const secs = v => Array.isArray(v) ? v.map(secs) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, secs(x)])) : sec(v);
  const sk = TL.start_at || 0, T = secs(TL.times);
  const at = s => s - sk;     // (a time in the timeline, after the click, as the page plays it)
  // (Chrome's desktop autoplay rule, which headless doesn't apply by default: media with sound needs a click first)
  const t = await L.open(page, {live: !show, fps: 30, launch: {extraArgs: ['--autoplay-policy=document-user-activation-required']}}), p = t.p;
  const css = (sel, prop, pseudo) => p.evaluate(([s, k, ps]) => { const e = document.querySelector(s); return e ? getComputedStyle(e, ps || null).getPropertyValue(k).trim() : null; }, [sel, prop, pseudo]);
  const num = async (sel, prop) => parseFloat(await css(sel, prop));
  await p.waitForTimeout(2500);
  if (show) await beforeButton();

  // ---- before the button ---------------------------------------------------------------------------------------
  async function beforeButton() {
    // what a viewer sees: elements with their own text, shown (no display: none, visible, opacity through every ancestor
    // above 0.05), on the screen, outside the button
    const stray = await p.evaluate(() => {
      const out = [], W = innerWidth, H = innerHeight;
      for (const e of document.querySelectorAll('body *')) {
        if (e.closest('.gob, .credit, script, style, title') || !e.getClientRects().length) continue;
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

    // a drag: press on a body (its drawn box's centre, a sphere's disc: a textured ball has no rings), move, let go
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

  }

  // ---- the button, then each step at its time ------------------------------------------------------------------
  // (the song's frame: the <object>'s media document; none before the click. Playwright gives it no URL in Firefox:
  // there, the page's one child frame)
  const songFrame = () => p.frames().find(f => f !== p.mainFrame() && (/\/music\//.test(f.url()) || (L.FIREFOX && !f.url())));
  // (Firefox loads an unrendered <object> anyway, bugzilla 2030271: there it may be loaded, but not playing)
  const f0 = songFrame();
  // the bodies' textures: how many boxes and balls the eye's view draws textured (a ball: its cube's faces)
  const textured = () => p.evaluate(() => {
    const cs = (e, k, ps) => getComputedStyle(e, ps)[k], all = q => [...document.querySelectorAll('.cam>' + q)];
    const box = all('.bodies>.bw>.bx').map(e => cs(e.querySelector('.f'), 'backgroundImage') !== 'none');
    const ball = all('.discs>.dw>.disc.tx').map(e => cs(e.querySelector('.q1'), 'backgroundImage') !== 'none');
    return { box: box.filter(x => x).length, boxes: box.length, ball: ball.filter(x => x).length, balls: ball.length };
  });
  const tx0 = await textured();
  let tx1 = null;
  const before = { frame: !!f0, playing: f0 ? await f0.evaluate(() => { const e = document.querySelector('video,audio'); return !!e && !e.paused; }).catch(() => false) : false, shown: await css('.song', 'display'), credit: await p.evaluate(() => { const e = document.querySelector('.goset>.credit'); return e && e.textContent; }) };
  // (the page's frames from the click until the song plays: what its start is counted in, below; and the room's growth
  // --rx in each until it's grown: read at one moment from here, a slow page was past it)
  // (shown: the first frame that has the song's <object> rendered, which loads and plays it)
  await p.evaluate(() => { const w = window.__fr = [], g = window.__rx = [], s = getComputedStyle(document.querySelector('.view')), o = getComputedStyle(document.querySelector('.song')); w.shown = null;
    const f = () => { if (window.__fr !== w) return; w.push(performance.now()); if (w.shown === null && o.display !== 'none') w.shown = performance.now(); if (!(g[g.length - 1] >= 1)) g.push(+s.getPropertyValue('--rx')); requestAnimationFrame(f); }; f(); });
  await p.click('.gob');
  const clickAt = await p.evaluate(() => new Promise(res => { let n = 0;
    const f = () => { const a = document.querySelector('.look').getAnimations().find(a => a.animationName === 'scam');
      if (a && a.startTime !== null) res(a.startTime); else if (++n > 300) res(null); else requestAnimationFrame(f); };
    f(); }));
  if (clickAt === null) { V.ok('button', false, 'no transition started on the click'); return; }
  const until = s => p.evaluate(ms => new Promise(res => { const f = () => document.timeline.currentTime >= ms ? res() : requestAnimationFrame(f); f(); }), clickAt + s * 1000);
  const steps = [];
  const songStep = (s, fn) => song && steps.push([s, fn]), step = (s, fn) => show && steps.push([s, fn]);

  // the song: playing, where in the file it began (from), and where it is against the animations' clock (off: its time
  // should be the timeline's time; read in its own document, on the clock both share, so a slow round trip adds nothing)
  const clickWall = clickAt + await p.evaluate(() => performance.timeOrigin);
  const songAt = async () => {
    const f = songFrame();
    if (!f) return null;
    // (broken: what only the page could do to a playing song: a pause, a seek, another rate; counted from the first reading on)
    const m = await f.evaluate(() => { const e = document.querySelector('video,audio');
      if (e && !e.__broken) { e.__broken = []; for (const k of ['pause', 'seeking', 'ratechange', 'emptied', 'ended']) e.addEventListener(k, () => e.__broken.push(k)); }
      return e && {t: e.currentTime, from: e.played.length ? e.played.start(0) : null, paused: e.paused, wall: performance.timeOrigin + performance.now(),
        doc: performance.timeOrigin, broken: [...e.__broken, ...(e.playbackRate !== 1 ? ['rate ' + e.playbackRate] : []), ...(e.played.length > 1 ? [e.played.length + ' pieces'] : [])]}; }).catch(() => null);
    return m && !m.paused && m.from !== null ? {...m, off: m.t - ((m.wall - clickWall) / 1000 + sk)} : null;
  };
  const heard = [];
  for (const s_ of [1.5, at(T.grow[1]), at(T.walls[0]), at(T.wipe[0])]) songStep(s_, async () => { heard.push(await songAt()); });
  songStep(at(T.wipe[0]) + 0.01, async () => {
    // Three things, judged apart: its element is rendered in the click's own frames, which starts it (how soon the sound then comes is
    // the browser's: 0.1 s with nothing else running, 1.2 s or 28 frames once on a loaded cloud VM; printed, not judged); it begins at
    // start_at + lead_in in the file (exact at any load: a mistake in either shows here); and it plays on from there unbroken. Unbroken: one document, no pause, seek
    // or other rate, and never more than 150 ms further ahead of the animations. How far it falls behind them is printed, not
    // judged: on a loaded machine Chrome's audio thread misses its turns and the song's clock loses them (0-65 ms here at
    // load 70, 273 ms once, on main's page too).
    const on = heard.filter(Boolean), offs = on.map(m => m.off), want = Math.max(0, TL.start_at || 0) + TL.song.lead_in;
    const late = on.length ? on[0].from - sk - offs[0] : Infinity;
    const [n, shown] = await p.evaluate(t => { const w = window.__fr; window.__fr = null; const upTo = x => w.filter(y => y > t[0] && y <= x).length; return [upTo(t[1]), w.shown === null ? null : upTo(w.shown)]; }, [clickAt, clickAt + Math.min(late, 1e6) * 1000]);
    const broken = [...new Set(on.flatMap(m => m.broken))], ahead = Math.max(0, ...offs.map((x, i) => x - Math.min(...offs.slice(0, i + 1))));
    if (on.some(m => m.doc !== on[0].doc)) broken.push('loaded again');
    const unbroken = !broken.length && on.every((m, i) => !i || m.t > on[i - 1].t) && ahead < 0.15;
    const ok = heard[heard.length - 1] && on.length > 1 && Math.abs(on[0].from - want) < 0.02 && unbroken && shown !== null && shown <= 2;
    V.ok('song', (!before.frame || (L.FIREFOX && !before.playing)) && before.shown === 'none' && !!before.credit && ok,
         `before the click: ${before.frame ? `already loaded${before.playing ? ', playing' : ', paused'}` : 'not loaded'} (display ${before.shown}), credit "${before.credit}"; after it: ` +
         (on.length ? `playing from ${on[0].from.toFixed(3)} s in (want ${want}), ${(late * 1000).toFixed(0)} ms or ${n} frames after it` : 'not playing') + `, rendered ${shown === null ? 'never' : shown + ' frames after it'} (at most 2)` +
         `, the song ${heard.map(m => m ? (m.off >= 0 ? '+' : '') + (m.off * 1000).toFixed(0) : 'silent').join(', ')} ms off the animations (at 1.5 s, the room grown, the walls, the wipe), ${broken.length ? 'BROKEN: ' + broken.join(', ') : 'unbroken'}`);
  });
  step(at(T.grow[1]) + 0.3, async () => {
    const g = await p.evaluate(() => window.__rx), part = g.filter(x => x > 0.02 && x < 0.98);
    V.ok('growing', part.length > 0 && g.every((x, i) => !i || x >= g[i - 1]), `--rx part-way in ${part.length} frames, never falling`);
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
  step(at(T.wipe[0]) - 0.2, async () => { tx1 = await textured(); });
  step(at(T.wipe[1]) + 0.3, async () => {
    const d = await num('.look', '--swd'), c = await css('.cam>.room>.k1', 'content', '::after');
    V.ok('wipe', d === 1 && c === 'none', `--swd ${d}; the floor's untextured overlay ${c === 'none' ? 'gone' : c}`);
  });
  step(at(T.wipe[1]) + 0.35, async () => {
    const e = await textured(), say = c => `${c.box}/${c.boxes} boxes and ${c.ball}/${c.balls} balls`;
    V.ok('textures', e.balls > 0 && [tx0, tx1].every(c => c.box + c.ball === 0) && e.box === e.boxes && e.ball === e.balls,
         `textured: ${say(tx0)} before the click, ${say(tx1)} just before the wipe, ${say(e)} after it`);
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
    // (held until the player has walked 30, up to 3 s of physics: a slow page walks less in a fixed time)
    let z1 = z0;
    await L.walkUntil(t, 'ArrowUp', async () => { z1 = (await L.state(p, ['Z0'])).Z0; return z0 - z1 > 30; }, 3);
    V.ok('play', z0 - z1 > 30, `the up arrow walked the player ${(z0 - z1).toFixed(1)} forward (focus on #${focus})`);
  });
  steps.sort((a, b) => a[0] - b[0]);
  for (const [s, fn] of steps) { await until(Math.max(0, s)); await fn(); }
  if (!show) return t.b.close();

  // every platform up (the engine raises them in physics time: wait in physics time)
  const n = await p.evaluate(() => { const s = getComputedStyle(document.getElementById('LS')); let k = 0; while (s.getPropertyValue('--PD' + k).trim() !== '') k++; return k; });
  const names = Array.from({length: n}, (_, k) => `PD${k}`);
  const up = n && await L.until(t, async () => { const s = await L.state(p, names); return Object.values(s).every(v => v < 0.1) && s; }, 3 * TL.platforms.rise_seconds + 5);
  const last = up || (n ? await L.state(p, names) : {});
  V.ok('platforms', n > 0 && !!up, n ? `${n} platforms, still lowered by ${Object.values(last).map(v => v.toFixed(1)).join(', ')}` : 'no PD registers on the page');
  await t.b.close();
}

(FRAMES ? V.run([{show: true}, {song: true}], o => L.own(() => main(o)), 2) : main({show: true, song: true})).then(V.done, V.crash);
