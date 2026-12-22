// rec.js: the recorder (rec.html). Captures this tab (getDisplayMedia, cropped to the game's frame by Region Capture
// where Chrome has it), hands the frames to worker.js to encode and keep, samples the engine's registers from the
// game's frame every animation frame (same origin), logs keys and mouse buttons, and on S uploads the last seconds to
// server.js: captures/<time>/f0001.jpg…, frames.json (each frame's time and state row), state.json, sheet-NN.jpg.
const $ = id => document.getElementById(id);
const game = $('game'), W = new Worker('worker.js');
const now = () => performance.timeOrigin + performance.now();
const DEF = 'css-fps/out/cascade.html', DBG = new URLSearchParams(location.search).has('dbg');
let track = null, capturing = false, cropped = false, surface = '', saving = false;
let cols = [], inis = [], reads = [], states = [], events = [];
const status = (s, cls = '') => { $('status').textContent = s; $('status').className = cls; };

// ---- the page to play
(async () => {
  const want = new URLSearchParams(location.search).get('page') || DEF;
  let pages = []; try { pages = await (await fetch('/rec/pages')).json(); } catch {}
  if (!pages.includes(want)) pages.unshift(want);
  for (const p of pages) $('page').add(new Option(p.replace('css-fps/out/', ''), p, false, p === want));
  game.src = '/' + want;
})();
$('page').onchange = () => { const p = $('page').value; history.replaceState(null, '', '?page=' + encodeURIComponent(p)); game.src = '/' + p; };

// ---- the state read each frame: every #INI register from #LS (the names #INI starts the engine with, so a row is a
// start state for tools/lib.js openAt), the camera, and each portal's window
function sampler() {
  const d = game.contentDocument; cols = []; inis = []; reads = [];
  if (!d) return;
  const add = (el, label, names, ini) => { if (!el) return; const cs = getComputedStyle(el); names.forEach((n, k) => { cols.push(label + n); inis.push(ini ? 'i' + ini[k] : null); reads.push([cs, '--' + n]); }); };
  let ini = [];
  for (const sh of d.styleSheets) {
    let rules; try { rules = sh.cssRules; } catch { continue; }
    for (const r of rules) if (r.selectorText === '#INI') { for (let i = 0; i < r.style.length; i++) if (r.style[i].startsWith('--i')) ini.push(r.style[i].slice(3)); break; }
    if (ini.length) break;
  }
  // (#INI's --ix0, --ioa0, --isc1 start the registers X0, OA0, SC1; --iPAs, --iYT keep their case)
  add(d.getElementById('LS'), '', ini.map(n => /^[a-z]+\d+$/.test(n) ? n.toUpperCase() : n), ini);
  add(d.querySelector('.cam'), 'cam.', ['ex', 'ey', 'ez', 'yo', 'vyt', 'cpt', 'crr']);
  for (const P of ['A', 'B']) {
    add(d.querySelector(`.cam>.p${P}`), `p${P}.`, ['ebh', 'wnr']);
    add(d.querySelector(`.cam>.p${P}>.win`), `w${P}.`, ['K', 'crop', 'wof', 'Ww', 'Wh', 'wx0', 'wx1', 'wy0', 'wy1', 'whit', 'wany', 'wmix', 'xn']);
  }
}
function sample() {
  requestAnimationFrame(sample);
  if (!capturing || !$('st').checked || !reads.length) return;
  const t = now(), row = [t];
  for (const [cs, n] of reads) { const v = parseFloat(cs.getPropertyValue(n)); row.push(Number.isFinite(v) ? +v.toPrecision(7) : null); }
  states.push(row);
  const keep = +$('keep').value * 1000 + 1500;
  while (states.length && states[0][0] < t - keep) states.shift();
  while (events.length && events[0][0] < t - keep) events.shift();
}
requestAnimationFrame(sample);

// ---- keys: S saves (in the game's frame too); the game's keys and mouse buttons are logged with the frames
const editable = el => el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));
function onKey(e) {
  if ((e.key === 's' || e.key === 'S') && !e.ctrlKey && !e.metaKey && !e.altKey && !editable(e.target)) { if (!e.repeat) save(); return; }
  if (capturing && e.isTrusted && !(e.type === 'keydown' && e.repeat)) events.push([now(), e.type === 'keydown' ? 'down' : 'up', e.key]);
}
function onMouse(e) { if (capturing) events.push([now(), e.type === 'mousedown' ? 'mdown' : 'mup', e.button]); }
addEventListener('keydown', onKey);
game.addEventListener('load', () => {
  const w = game.contentWindow;
  for (const ty of ['keydown', 'keyup']) w.addEventListener(ty, onKey, true);
  for (const ty of ['mousedown', 'mouseup']) w.addEventListener(ty, onMouse, true);
  sampler();
});

// ---- capture
function cfg() {
  const r = game.getBoundingClientRect();
  const crop = cropped || surface !== 'browser' ? null : { x: r.left / innerWidth, y: r.top / innerHeight, w: r.width / innerWidth, h: r.height / innerHeight };
  W.postMessage({ cfg: { keep: +$('keep').value * 1000, crop, scale: $('res').value === 'css' ? 1 / devicePixelRatio : 1 } });
  $('save').textContent = `Save last ${$('keep').value} s (S)`;
}
$('keep').onchange = $('res').onchange = cfg;
addEventListener('resize', cfg);

$('start').onclick = async () => {
  if (capturing) { track.stop(); return stopped(); }
  holdUntil = 0;
  let stream;
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: { ideal: 60 } }, audio: false,
      preferCurrentTab: true, selfBrowserSurface: 'include', surfaceSwitching: 'exclude' });
  } catch (e) { return status('capture refused: ' + e.message, 'err'); }
  track = stream.getVideoTracks()[0];
  surface = track.getSettings().displaySurface || '';
  cropped = false;
  if (window.CropTarget && surface === 'browser' && !new URLSearchParams(location.search).has('nocrop')) { try { await track.cropTo(await CropTarget.fromElement(game)); cropped = true; } catch {} }
  track.addEventListener('ended', stopped);
  W.postMessage({ cmd: 'reset' }); cfg();
  if (window.MediaStreamTrackProcessor) feed(0);
  else {                                // (Safari, Firefox: frames through a <video>, one ImageBitmap per new frame)
    const v = document.createElement('video');
    Object.assign(v.style, { position: 'fixed', left: '-10px', top: '0', width: '1px', height: '1px' });
    v.muted = true; v.srcObject = stream; document.body.append(v); await v.play();
    const step = async () => { if (!capturing) return v.remove(); const t = now(); const bm = await createImageBitmap(v); W.postMessage({ bitmap: bm, t }, [bm]); v.requestVideoFrameCallback(step); };
    v.requestVideoFrameCallback(step);
  }
  capturing = true; states = []; events = [];
  $('bar').classList.add('on'); $('start').textContent = 'Stop capture'; $('save').disabled = false;
  status(surface === 'browser' ? (cropped ? 'capturing the game' : 'capturing this tab') : `capturing a ${surface || 'screen'} (not cropped to the game)`);
  game.focus();
};
// The frames reach the worker through a clone of the track. A capture sends its first frame at once; now and then
// (seen in Chromium on Xvfb, more often when started right after the page loads) it sends none at all: then a new
// clone and processor, up to three times.
let feedTrack = null, firstSeen = false, watchdog = 0;
function feed(k) {
  if (feedTrack) feedTrack.stop();
  feedTrack = track.clone(); firstSeen = false;
  const proc = new MediaStreamTrackProcessor({ track: feedTrack });
  W.postMessage({ readable: proc.readable }, [proc.readable]);
  clearTimeout(watchdog);
  watchdog = setTimeout(() => {
    if (firstSeen || !capturing) return;
    if (k < 3) { if (DBG) console.log('no first frame: restarting the feed'); feed(k + 1); }
    else { status('the capture sends no frames: stop it and start it again', 'err'); holdUntil = Infinity; }
  }, 1500);
}
function stopped() {
  clearTimeout(watchdog); if (feedTrack) { feedTrack.stop(); feedTrack = null; }
  capturing = false;
  $('bar').classList.remove('on'); $('start').textContent = 'Start capture'; $('save').disabled = true;
  status('capture stopped');
}
let lastStats = null, holdUntil = 0;
const pending = new Map(); let nextId = 1;
const ask = m => new Promise(ok => { const id = nextId++; pending.set(id, ok); W.postMessage({ ...m, id }); });
W.onmessage = ({ data: m }) => {
  if (m.stats) { lastStats = m.stats; if (capturing && !saving && performance.now() > holdUntil) { status(m.stats.got ? `keeping ${(m.stats.span / 1000).toFixed(1)} s · ${m.stats.fps} fps · encode ${m.stats.enc.toFixed(0)} ms${m.stats.got > m.stats.fps ? ` · ${m.stats.got - m.stats.fps} skipped` : ''}${m.stats.drops ? ` · ${m.stats.drops} dropped` : ''}` : `keeping ${(m.stats.span / 1000).toFixed(1)} s · no new frames (the picture isn't changing)`); if (DBG) console.log('stats ' + JSON.stringify(m.stats)); } }
  if (m.first) firstSeen = true;
  if (m.dbg && DBG) console.log('worker: ' + m.dbg);
  if (m.error) { status('capture error: ' + m.error, 'err'); holdUntil = Infinity; }
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.snap || m.sheets); pending.delete(m.id); }
};

// ---- save
const pad = (n, k = 2) => String(n).padStart(k, '0');
function stampName() { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`; }
const put = (name, file, body) => fetch(`/rec/save/${name}/${file}`, { method: 'PUT', body }).then(r => { if (!r.ok) throw new Error(file + ': ' + r.status); });
async function save() {
  if (!capturing || saving) return;
  saving = true;
  const tPress = now();
  try {
    const snap = await ask({ cmd: 'snap' });
    if (!snap.length) throw new Error('no frames yet');
    const name = stampName(), t0 = snap[0].t, rel = t => Math.round((t - t0) * 10) / 10;
    const st = states.filter(r => r[0] >= t0 - 500 && r[0] <= tPress + 50);
    let j = -1;
    const frames = snap.map((f, i) => {
      while (j + 1 < st.length && st[j + 1][0] <= f.t) j++;
      return { f: `f${pad(i + 1, 4)}.jpg`, t: rel(f.t), dt: i ? rel(f.t) - rel(snap[i - 1].t) : 0, st: j };
    });
    const d = game.contentDocument, bid = d && d.querySelector('.bid');
    const meta = { page: $('page').value, build: bid ? bid.textContent : '', ua: navigator.userAgent, dpr: devicePixelRatio,
      view: [game.clientWidth, game.clientHeight], surface, cropped, res: $('res').value, keep: +$('keep').value,
      saved: rel(tPress), note: 'times: ms from the first frame; a frame\'s time is when the encoder got it, its state row the last sampled at or before then (the frame shows the state of a frame or two earlier); st: index into state.json rows',
      frames };
    status(`saving ${snap.length} frames…`);
    let k = 0;
    const jobs = snap.map((f, i) => () => put(name, frames[i].f, f.blob).then(() => status(`saving ${++k}/${snap.length}…`)));
    await Promise.all(Array.from({ length: 6 }, async () => { while (jobs.length) await jobs.shift()(); }));
    await put(name, 'state.json', JSON.stringify({ cols: ['t', ...cols], ini: [null, ...inis], rows: st.map(r => [rel(r[0]), ...r.slice(1)]),
      events: events.filter(e => e[0] >= t0 - 500).map(e => [rel(e[0]), e[1], e[2]]) }));
    const sheets = await ask({ cmd: 'sheets', frames: snap, t0 });
    for (let i = 0; i < sheets.length; i++) await put(name, `sheet-${pad(i + 1)}.jpg`, sheets[i]);
    await put(name, 'frames.json', JSON.stringify(meta, null, 1));     // (last: the viewer lists a capture once this exists)
    $('status').innerHTML = '';
    $('status').append(`saved captures/${name} (${snap.length} frames) · `, Object.assign(document.createElement('a'), { href: 'view.html#' + name, target: '_blank', textContent: 'view' }));
    $('status').className = 'ok'; holdUntil = performance.now() + 8000;
  } catch (e) { status('save failed: ' + e.message, 'err'); holdUntil = performance.now() + 8000; }
  saving = false;
  game.focus();
}
$('save').onclick = save;
