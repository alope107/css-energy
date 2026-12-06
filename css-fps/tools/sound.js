// sound.js [page.html]: the sounds, pass/fail (sfx/README.md). Serves the page's folder over plain HTTP (no
// special headers; from file:// the gate may not load its sounds: silent) and launches Chrome with its desktop autoplay
// policy (sound only after a click).
//   load     nothing loads before a click
//   A, B     a shot that opens portal A (B): the click loads the sound page once, which plays A's (B's) sound
//   again    a second A shot plays again, within 600 ms of the press (it starts at the release; the first sound of a page is slower: Chrome
//            starts its audio output)
//   blocked  a shot that doesn't land plays the blocked buzz (x)
//   pick     a tractor click plays the pick (p), on a body or not; launch: holding one, a click plays the launch (l)
//   reset    the reset tile plays the reset sound (r)
//   quiet    Enter (the next gun) and Space (a jump) don't load the page
//   many     30 shots in a row each play (the sounds have no cap), in one frame
//   after    #app still has the focus (each click adds a history entry: form submissions always push)
// The times are from the press (mouse down) to the sound's start (seen playing, less its currentTime).
const http = require('http'), fs = require('fs'), path = require('path');
const B = require('../../shared/js/browser.js').profile('physics');
const L = require('./lib.js');
const page = path.resolve(process.argv[2] || 'out/riftlab.html');
let fails = 0;
const ok = (name, cond, msg) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${name}: ${msg}`); if (!cond) fails++; };
const r1 = v => Math.round(v * 10) / 10;
const timeout = (ms, v) => new Promise(r => setTimeout(() => r(v), ms));
const TYPES = {'.html': 'text/html; charset=utf-8', '.ogg': 'audio/ogg'};

(async () => {
  const dir = path.dirname(page);
  const srv = http.createServer((q, r) => {
    const f = path.join(dir, decodeURIComponent(q.url.split('?')[0]));
    if (!f.startsWith(dir + path.sep) || !fs.existsSync(f) || !fs.statSync(f).isFile()) { r.writeHead(404); return r.end(); }
    r.writeHead(200, {'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream'});
    fs.createReadStream(f).pipe(r);
  });
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const b = await B.launch({extraArgs: ['--autoplay-policy=document-user-activation-required']});
  const p = await b.newPage({viewport: {width: 960, height: 540}});
  await p.goto(`http://127.0.0.1:${srv.address().port}/${path.basename(page)}`);
  const info = await p.evaluate(() => JSON.parse(document.documentElement.outerHTML.match(/<!--BODYINFO (.*?)-->/)[1]));
  const t = {b, p, cdp: await p.context().newCDPSession(p), info};
  const hist0 = await p.evaluate(() => history.length);
  // each load of the sound page (sfx/gate.<hash>.html, in the one sandboxed frame #snd: out of process, polled), and
  // what it played: which sound (a or b, by the source it picked) and when it was first seen playing (backdated by its
  // currentTime)
  const loads = [];
  p.on('framenavigated', f => /\/sfx\/gate\.[0-9a-f]+\.html/.test(f.url()) && loads.push({f, sound: null, start: null}));
  let polling = true;
  const poll = (async () => {
    while (polling) {
      const e = loads[loads.length - 1];
      if (e && e.start === null) {
        const got = await Promise.race([timeout(100, null), e.f.evaluate(() => { const a = document.querySelector('audio'); const k = [...a.querySelectorAll('source')].findIndex(s => s.src === a.currentSrc);
          return !a.paused && a.currentTime > 0 ? [k, a.currentTime] : null; }).catch(() => null)]);
        if (got && loads[loads.length - 1] === e) { e.sound = 'abxplr'[got[0]]; e.start = Date.now() - Math.round(got[1] * 1000); }
      }
      await timeout(15);
    }
  })();
  const NM = ['PAs', 'PAx', 'PAz', 'PBs', 'PBx', 'PBz', 'WP', 'GI'];
  await p.waitForTimeout(1800);
  ok('load', loads.length === 0, `${loads.length} sound page loads before any click`);

  // with gun w (0 tractor, 1 A, 2 B) aim at world point pt (or page point xy) and click; what played in the next 1.4 s
  const click = async (w, pt, xy, opts = {}) => {
    const s0 = await L.state(p, NM), n0 = loads.length;
    // (each notch waits for the gun to change: on a loaded page the change lands a frame or more late, and a check right
    // after the notch sent one notch too many)
    for (let k = 0; k < 4 && w !== null; k++) {
      const g0 = (await L.state(p, ['WP'])).WP; if (g0 === w) break;
      await L.wheel(t, 100);
      for (let j = 0; j < 25 && (await L.state(p, ['WP'])).WP === g0; j++) await p.waitForTimeout(40);
    }
    const [x, y] = xy || await L.aim(t, pt);
    await p.mouse.move(x, y); await p.waitForTimeout(80);
    const t0 = Date.now();
    await p.mouse.down(); await p.waitForTimeout(100); await p.mouse.up();
    await p.waitForTimeout(opts.wait ?? 1400);
    const s1 = await L.state(p, NM);
    const fresh = loads.slice(n0);
    return {s0, s1, loads: fresh.length, fresh: fresh.filter(x => x.start !== null).map(x => ({url: x.sound + '.ogg', ms: x.start - t0}))};
  };
  const desc = r => `gun ${r.s1.WP}; ${r.loads} page load${r.loads === 1 ? '' : 's'}; ` + (r.fresh.map(x => `${x.url} started +${x.ms} ms`).join('; ') || 'no sound');
  const one = (r, url) => r.loads === 1 && r.fresh.length === 1 && r.fresh[0].url === url;

  let r = await click(1, [0, 0, 200]);
  ok('A', r.s1.PAs === 1 && one(r, 'a.ogg'), `portal A on surface ${r.s1.PAs} at z ${r1(r.s1.PAz)}; ${desc(r)}`);
  r = await click(2, [-150, 0, 150]);
  ok('B', r.s1.PBs === 1 && one(r, 'b.ogg'), `portal B on surface ${r.s1.PBs} at x ${r1(r.s1.PBx)}; ${desc(r)}`);
  r = await click(1, [150, 0, 100]);
  ok('again', Math.abs(r.s1.PAx - r.s0.PAx) > 50 && one(r, 'a.ogg') && r.fresh[0].ms < 600,
     `portal A moved x ${r1(r.s0.PAx)} -> ${r1(r.s1.PAx)}; ${desc(r)}`);
  // a shot at the block's side (portals go on the room's surfaces and platform tops, not sides: smoke.js 'platform')
  const Q = info.plats[1], side = [Q.x + Q.hx * 0.5, -Q.top / 2, Q.z + Q.hz];
  r = await click(1, side);
  ok('blocked', Math.abs(r.s1.PAx - r.s0.PAx) < 0.5 && Math.abs(r.s1.PAz - r.s0.PAz) < 0.5 && one(r, 'x.ogg'),
     `a shot at the block's side (${side.map(r1)}): portal A stayed at (${r1(r.s1.PAx)}, ${r1(r.s1.PAz)}); ${desc(r)}`);
  r = await click(0, [0, 0, 250]);
  ok('pick', r.s1.WP === 0 && r.s1.GI === 0 && one(r, 'p.ogg'), `a tractor click on the floor: weapon ${r.s1.WP}, holding ${r.s1.GI}; ${desc(r)}`);
  const tile = await p.evaluate(() => { const e = document.querySelector('.gr .q.qr').getBoundingClientRect(); return [e.left + e.width / 2, e.top + e.height / 2]; });
  r = await click(null, null, tile);
  ok('reset', one(r, 'r.ogg'), `the reset tile: portal A back on surface ${r.s1.PAs}; ${desc(r)}`);
  {
    // from the start state (after reset): pick body 3 (the stack's top, as smoke.js), then launch it over the stack
    await p.waitForTimeout(1500);
    const s = await L.state(p, ['X3', 'Y3', 'Z3']);
    const xy = await L.aim(t, [s.X3, s.Y3, s.Z3]);
    r = await click(0, null, xy);
    const held = r.s1.GI;
    ok('pick body', held > 0 && one(r, 'p.ogg'), `a tractor click on body 3: holding ${held}; ${desc(r)}`);
    const A = await L.arena(t);
    await p.waitForTimeout(600);     // (held over 0.8 s before the launch: the width reads the held flag 0.8 s late, gen.py)
    r = await click(0, null, [xy[0], xy[1] - 80 * A.u], {wait: 900});
    ok('launch', held > 0 && r.s0.GI > 0 && r.s1.GI === 0 && one(r, 'l.ogg'), `holding ${r.s0.GI}, a click: holding ${r.s1.GI}; ${desc(r)}`);
  }
  {
    const n0 = loads.length;
    await L.tap(t, 'Enter'); await p.waitForTimeout(1000);
    const n1 = loads.length;
    await L.tap(t, ' '); await p.waitForTimeout(1000);
    ok('quiet keys', loads.length === n0, `Enter (the next gun): ${n1 - n0}, Space (a jump): ${loads.length - n1} sound page loads`);
  }
  {
    // 30 shots, alternating guns, 0.5 s apart: every one that lands plays (no cap); still one sound frame
    const pts = [[0, 0, 200], [-150, 0, 150], [150, 0, 100], [50, 0, 250], [-60, 0, 180], [100, 0, 160]];
    let landed = 0, played = 0;
    const ms = [];
    for (let k = 0; k < 30; k++) {
      let q;
      try { q = await click(1 + (k % 2), pts[k % pts.length], null, {wait: 400}); } catch (e) { continue; }   // (an aim lib.js can't reach)
      const moved = ['x', 'z'].some(c => Math.abs(q.s1[`P${'AB'[k % 2]}${c}`] - q.s0[`P${'AB'[k % 2]}${c}`]) > 1);
      if (moved) { landed++; if (q.fresh.length === 1 && q.fresh[0].url === 'ab'[k % 2] + '.ogg') { played++; ms.push(q.fresh[0].ms); } }
    }
    ms.sort((a, b) => a - b);
    const nsnd = p.frames().filter(f => f.parentFrame() === p.mainFrame()).length;
    if (landed < 20) console.log('  (the click-to-play layer: ' + await p.evaluate(() => getComputedStyle(document.querySelector('.fz')).display) + ', focus on #' + await p.evaluate(() => document.activeElement.id) + ')');
    ok('many', landed >= 20 && played === landed && nsnd === 1, `30 shots: ${landed} landed (moved their portal), ${played} of them played their sound (median +${ms[ms.length >> 1]} ms); ${nsnd} frame under the page`);
  }
  const k = await p.evaluate(() => [document.activeElement.id, history.length]);
  ok('after', k[0] === 'app', `focus on #${k[0]}; history ${hist0} -> ${k[1]}`);
  polling = false; await poll;
  await b.close();
  srv.close();
  console.log(fails ? `${fails} failed` : 'all passed');
  process.exit(fails ? 1 : 0);
})();
