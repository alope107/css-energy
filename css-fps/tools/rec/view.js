// view.js: the frames viewer (view.html). Lists captures (server.js /rec/list), shows one frame at a time with its
// state row and the input around it, and keeps notes: a capture note and marked frames, each with a note
// (captures/<name>/notes.json: {note, marks: [{f, note}]}).
const $ = id => document.getElementById(id);
let cap = null, meta = null, state = null, i = 0, marks = new Map(), playing = null, dirty = false;
const CAPS = '/rec/cap/';

async function list() {
  const caps = await (await fetch('/rec/list')).json();
  $('list').innerHTML = '';
  for (const c of caps) {
    const d = document.createElement('div');
    d.dataset.name = c.name;
    d.innerHTML = `${c.name}<small>${c.frames} frames · ${c.page.replace('css-fps/out/', '')}${c.marks ? ` · ${c.marks} marked` : ''}</small>`;
    d.onclick = () => { location.hash = c.name; };
    $('list').append(d);
  }
  if (!location.hash && caps.length) location.hash = caps[0].name; else load();
}

async function load() {
  const name = decodeURIComponent(location.hash.slice(1));
  if (!name || name === cap) return;
  if (dirty && !confirm('Notes not saved. Leave anyway?')) { location.hash = cap; return; }
  cap = name; dirty = false; $('saved').textContent = '';
  for (const d of $('list').children) d.classList.toggle('cur', d.dataset.name === name);
  meta = await (await fetch(CAPS + name + '/frames.json')).json();
  try { state = await (await fetch(CAPS + name + '/state.json')).json(); } catch { state = null; }
  let notes = { note: '', marks: [] };
  try { const r = await fetch(CAPS + name + '/notes.json'); if (r.ok) notes = await r.json(); } catch {}
  $('note').value = notes.note || '';
  marks = new Map(notes.marks.map(m => [m.f, m.note || '']));
  $('slider').max = meta.frames.length - 1;
  for (const f of meta.frames) new Image().src = CAPS + name + '/' + f.f;     // (preload: stepping is then instant)
  show(marks.size ? meta.frames.findIndex(f => marks.has(f.f)) : meta.frames.length - 1);
}

const col = n => state ? state.cols.indexOf(n) : -1;
function val(row, n, d = 1) { const k = col(n); return k < 0 || row[k] == null ? '–' : (+row[k]).toFixed(d); }
function show(k) {
  if (!meta) return;
  i = Math.max(0, Math.min(meta.frames.length - 1, k));
  const f = meta.frames[i];
  $('img').src = CAPS + cap + '/' + f.f;
  $('slider').value = i;
  $('pos').textContent = `${f.f.replace('.jpg', '')}  ${i + 1}/${meta.frames.length}  ${f.t.toFixed(0)} ms  (+${f.dt.toFixed(0)})`;
  $('imgbox').classList.toggle('marked', marks.has(f.f));
  strip(); marksList();
  // the state the frame most likely shows (its row; the frame lags a row or two)
  const row = state && f.st >= 0 ? state.rows[f.st] : null;
  if (!row) { $('state').textContent = state ? 'no state for this frame' : 'no state saved'; }
  else {
    const P = s => `s${val(row, `P${s}s`, 0)} (${val(row, `P${s}x`, 0)}, ${val(row, `P${s}y`, 0)}, ${val(row, `P${s}z`, 0)})`;
    const W = s => `K${val(row, `w${s}.K`, 2)} ${val(row, `w${s}.Ww`, 0)}x${val(row, `w${s}.Wh`, 0)} wof${val(row, `w${s}.wof`, 0)} hit${val(row, `w${s}.whit`, 0)} any${val(row, `w${s}.wany`, 0)} mix${val(row, `w${s}.wmix`, 0)} near${val(row, `p${s}.wnr`, 0)}`;
    $('state').textContent =
      `state row ${f.st} at ${row[0].toFixed(0)} ms\n` +
      `player  ${val(row, 'X0', 0)}, ${val(row, 'Y0', 0)}, ${val(row, 'Z0', 0)}  v ${val(row, 'VX0', 0)}, ${val(row, 'VY0', 0)}, ${val(row, 'VZ0', 0)}\n` +
      `eye     ${val(row, 'cam.ex', 0)}, ${val(row, 'cam.ey', 0)}, ${val(row, 'cam.ez', 0)}  yaw ${val(row, 'cam.yo', 3)} pitch ${val(row, 'cam.cpt', 3)} roll ${val(row, 'cam.crr', 3)}\n` +
      `portal A ${P('A')}\nportal B ${P('B')}\nwindow A ${W('A')}\nwindow B ${W('B')}`;
  }
  const ev = state ? state.events.filter(e => Math.abs(e[0] - f.t) < 600) : [];
  $('input').textContent = ev.length ? ev.map(e => `${(e[0] - f.t).toFixed(0).padStart(5)} ms  ${e[1]} ${e[2]}`).join('\n') : '(none within 0.6 s)';
}
function strip() {
  const n = meta.frames.length, x = k => `${(k / Math.max(1, n - 1)) * 100}%`, T = meta.frames[n - 1].t || 1;
  $('strip').innerHTML = '';
  meta.frames.forEach((f, k) => { if (marks.has(f.f)) { const e = document.createElement('i'); e.style.left = x(k); $('strip').append(e); } });
  for (const e of state ? state.events : []) if (e[0] >= 0 && e[0] <= T) { const u = document.createElement('u'); u.style.left = `${e[0] / T * 100}%`; $('strip').append(u); }
  const b = document.createElement('b'); b.style.left = x(i); $('strip').append(b);
}
function marksList() {
  const box = $('marks'); box.innerHTML = '';
  if (!marks.size) { box.textContent = 'none: press M on a frame that shows it'; return; }
  for (const [f, note] of [...marks].sort()) {
    const d = document.createElement('div'), a = document.createElement('a'), t = document.createElement('textarea');
    a.textContent = f.replace('.jpg', ''); a.onclick = () => show(meta.frames.findIndex(x => x.f === f));
    t.value = note; t.placeholder = 'what to look at';
    t.oninput = () => { marks.set(f, t.value); dirty = true; $('saved').textContent = ''; };
    d.append(a, t); box.append(d);
  }
}
function toggleMark() {
  const f = meta.frames[i].f;
  if (marks.has(f)) marks.delete(f); else marks.set(f, '');
  dirty = true; $('saved').textContent = ''; show(i);
}
async function saveNotes() {
  const body = JSON.stringify({ note: $('note').value, marks: [...marks].sort().map(([f, note]) => ({ f, note })) }, null, 1);
  const r = await fetch(`/rec/save/${cap}/notes.json`, { method: 'PUT', body });
  $('saved').textContent = r.ok ? `saved captures/${cap}/notes.json` : 'save failed';
  if (r.ok) { dirty = false; list(); }
}
function play() {
  if (playing) { clearTimeout(playing); playing = null; $('play').textContent = '▶'; return; }
  $('play').textContent = '❚❚';
  if (i >= meta.frames.length - 1) show(0);
  const step = () => { if (i >= meta.frames.length - 1) return play(); show(i + 1); playing = setTimeout(step, Math.max(8, meta.frames[i + 1] ? meta.frames[i + 1].dt : 16)); };
  playing = setTimeout(step, 16);
}

$('slider').oninput = () => show(+$('slider').value);
$('strip').onclick = e => { const r = $('strip').getBoundingClientRect(); show(Math.round((e.clientX - r.left) / r.width * (meta.frames.length - 1))); };
$('play').onclick = play;
$('savenotes').onclick = saveNotes;
$('note').oninput = () => { dirty = true; $('saved').textContent = ''; };
addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); return saveNotes(); }
  if (e.target.tagName === 'TEXTAREA' || !meta) return;
  const n = e.shiftKey ? 10 : 1;
  if (e.key === 'ArrowRight') show(i + n);
  else if (e.key === 'ArrowLeft') show(i - n);
  else if (e.key === 'Home') show(0);
  else if (e.key === 'End') show(meta.frames.length - 1);
  else if (e.key === ' ') play();
  else if (e.key === 'm' || e.key === 'M') toggleMark();
  else return;
  e.preventDefault();
});
addEventListener('hashchange', load);
addEventListener('beforeunload', e => { if (dirty) e.preventDefault(); });
list();
