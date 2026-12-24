// invreport.js: the invariant checkers' common driver half (harness only): runs a world's scenes through the stepper,
// judges them (lib/invariants.js), prints the verdict (../../../shared/js/verdict.js) and writes an HTML report.
// Used by tools/invariants.js (css-physics) and ../../../css-fps/tools/invariants.js.
const fs = require('fs'), path = require('path');
const I = require('./invariants.js');

const CHECKS = {
  'apart sphere/box': 'no contact at a distance: a body whose nearest thing is a sphere/box partner keeps free flight',
  'apart box/box': 'no contact at a distance: a body whose nearest thing is a box/box partner keeps free flight',
  'apart sphere/sphere': 'no contact at a distance: a body whose nearest thing is a sphere/sphere partner keeps free flight',
  'apart plane': 'no contact at a distance: a body whose nearest thing is a plane or platform keeps free flight',
  spin: 'orientation and spin persist in free flight',
  depth: 'no deep interpenetration (body/body, body/plane, body/platform)',
  energy: 'energy does not grow without input',
  settle: 'the scene settles: every body asleep by the end (else: its creep)',
  rest: 'a scene at rest stays put until it sleeps',
};

// judge one stepped scene: {check: result} for the scene's checks
function judge(W, sc, rows) {
  const A = I.analyse(W, rows), out = {};
  const want = new Set(sc.judge);
  if (want.has('apart') || want.has('spin')) {
    const f = I.free(W, A);
    if (want.has('apart')) for (const k of I.KINDS) out[`apart ${k}`] = f.apart[k];
    if (want.has('spin')) out.spin = f.spin;
  }
  if (want.has('depth')) out.depth = I.depth(W, A);
  if (want.has('energy')) { const e = I.energyCheck(W, A); out.energy = e; out.energy.series = e.E; }
  if (want.has('settle')) out.settle = I.settle(W, A);
  if (want.has('rest')) out.rest = I.rest(W, A);
  return {out, A};
}

// rows around a failure for its bodies: what --dump prints
function dump(W, A, step, bodies, k = 3) {
  const lines = [];
  for (let s = Math.max(0, step - k); s <= Math.min(A.S.length - 1, step + k); s++) for (const i of bodies) {
    const b = A.S[s][i], near = A.G[s][i].reduce((m, g) => (g.gap < m.gap ? g : m), {gap: Infinity});
    lines.push(`  step ${s} body ${i}: x ${b.c.map(v => v.toFixed(3)).join(' ')} q ${b.q.map(v => v.toFixed(4)).join(' ')} ` +
      `v ${b.v.map(v => v.toFixed(2)).join(' ')} w ${b.w.map(v => v.toFixed(3)).join(' ')} sc ${b.sc.toFixed(1)}; nearest ${near.other} ${near.gap.toFixed(2)} px`);
  }
  return lines;
}

// results: [{seed, family, note, checks: {name: result}, repro, view}] -> verdict lines, one per family × check
function verdicts(V, results, families) {
  for (const fam of families) for (const ck of Object.keys(CHECKS)) {
    const rs = results.filter(r => r.family === fam && r.checks[ck]);
    if (!rs.length) continue;
    const bad = rs.filter(r => r.checks[ck].bad);
    const n = rs.reduce((a, r) => a + r.checks[ck].n, 0), nb = rs.reduce((a, r) => a + r.checks[ck].bad, 0);
    const unit = ck.startsWith('apart') ? 'free body-steps' : {apart: 'free body-steps', spin: 'free body-steps', depth: 'body-steps × contacts', energy: 'steps', settle: 'bodies', rest: 'bodies'}[ck];
    if (!n && !bad.length) { if (!ck.startsWith('apart')) console.log(`SKIP ${fam} ${ck}: nothing to check in ${rs.length} scenes`); continue; }
    if (!bad.length) {
      const extra = ck === 'depth' ? `; deepest ${Math.max(...rs.map(r => r.checks[ck].deepest)).toFixed(2)} px (limit ${rs[0].checks[ck].lim.toFixed(2)})` : '';
      const known = rs.filter(r => r.checks[ck].known).length;
      V.ok(`${fam} ${ck}`, n > 0, `${rs.length} scenes, ${n} ${unit} checked${extra}${known ? `; ${known} known limit${known > 1 ? 's' : ''} (KNOWN above)` : ''}`);
      continue;
    }
    const w = bad.reduce((m, r) => (!m || r.checks[ck].worst.x > m.checks[ck].worst.x ? r : m), null);
    V.ok(`${fam} ${ck}`, false, `${bad.length} of ${rs.length} scenes (${nb} of ${n} ${unit}); worst seed ${w.seed} step ${w.checks[ck].worst.step}: ${w.checks[ck].worst.what}`);
    for (const r of bad) console.log(`  seed ${r.seed} ${fam} ${ck}, step ${r.checks[ck].worst.step}, bodies ${r.checks[ck].worst.bodies.join(',')}: ` +
      `${I.fmt(r.checks[ck].worst.measured, 3)} (allowed ${I.fmt(r.checks[ck].worst.allowed, 3)})${r.note ? '; ' + r.note : ''}\n    repro: ${r.repro}` + (r.view ? `\n    see: ${r.view}` : ''));
  }
}

const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
// a series as a small inline SVG line (energy, a residual), with the failing step marked
function spark(ys, mark, w = 360, h = 60) {
  const lo = Math.min(...ys), hi = Math.max(...ys), sx = w / Math.max(1, ys.length - 1), sy = hi > lo ? (h - 8) / (hi - lo) : 0;
  const pts = ys.map((y, i) => `${(i * sx).toFixed(1)},${(h - 4 - (y - lo) * sy).toFixed(1)}`).join(' ');
  const mx = mark * sx;
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img"><polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${pts}"/>` +
    `<line x1="${mx}" x2="${mx}" y1="0" y2="${h}" stroke="#d1242f" stroke-dasharray="3 2"/></svg>`;
}

function html(title, results, families, summary, meta) {
  const rows = [];
  for (const fam of families) for (const ck of Object.keys(CHECKS)) {
    const rs = results.filter(r => r.family === fam && r.checks[ck]);
    if (!rs.length) continue;
    const bad = rs.filter(r => r.checks[ck].bad);
    rows.push(`<tr class="${bad.length ? 'fail' : 'pass'}"><td>${bad.length ? 'FAIL' : 'PASS'}</td><td>${fam} ${ck}</td><td>${esc(CHECKS[ck])}</td><td>${bad.length} of ${rs.length} scenes</td></tr>`);
  }
  const cases = [];
  for (const r of results) for (const [ck, c] of Object.entries(r.checks)) {
    if (!c.bad) continue;
    const plot = ck === 'energy' && c.series ? `<figure>${spark(c.series, c.worst.step)}<figcaption>energy per step (red: the worst rise)</figcaption></figure>` : '';
    cases.push(`<section><h3>seed ${r.seed} · ${r.family} · ${ck}</h3><p>${esc(c.worst.what)}</p>` +
      `<p>step ${c.worst.step}, bodies ${c.worst.bodies.join(', ')}: measured ${I.fmt(c.worst.measured, 3)}, allowed ${I.fmt(c.worst.allowed, 3)}; ${c.bad} of ${c.n} in this scene</p>` +
      (r.note ? `<p>${esc(r.note)}</p>` : '') + plot +
      `<p>Reproduce: <code>${esc(r.repro)}</code></p>` + (r.view ? `<p>See it: ${r.viewHtml || esc(r.view)}</p>` : '') + `</section>`);
  }
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>${esc(title)}</title><style>
body{font:15px/1.5 system-ui,sans-serif;max-width:980px;margin:2em auto;padding:0 1em;color:#1f2328;background:#fff}
@media (prefers-color-scheme:dark){body{color:#e6edf3;background:#0d1117}code{background:#161b22}}
table{border-collapse:collapse;width:100%}td{padding:.3em .6em;border-bottom:1px solid #8884}
tr.fail td:first-child{color:#d1242f;font-weight:600}tr.pass td:first-child{color:#1a7f37;font-weight:600}
code{background:#f6f8fa;padding:.1em .3em;border-radius:4px;font-size:13px;word-break:break-all}
section{border-top:1px solid #8884;margin-top:1.2em}figure{margin:.5em 0}figcaption{font-size:12px;opacity:.7}
</style></head><body><h1>${esc(title)}</h1><p>${esc(meta)}</p><p><b>${esc(summary)}</b></p>
<table>${rows.join('')}</table><h2>Failures</h2>${cases.join('') || '<p>none</p>'}</body></html>`;
}

// every scene's verdicts to the file json, and what changed since the run whose verdicts are in the file against
function compare(results, json, against) {
  const flat = Object.fromEntries(results.map(r => [`${r.seed} ${r.name}`, Object.fromEntries(Object.entries(r.checks).map(([k, c]) =>
    [k, {bad: c.bad, x: c.worst ? +c.worst.x.toFixed(3) : 0, ...(k === 'depth' ? {deepest: +c.deepest.toFixed(2)} : {}), what: c.worst ? c.worst.what : ''}]))]));
  if (json) fs.writeFileSync(json, JSON.stringify(flat));
  if (!against) return;
  const was = JSON.parse(fs.readFileSync(against, 'utf8')), changed = {fixed: [], broken: []};
  for (const [sc, cs] of Object.entries(flat)) for (const [k, c] of Object.entries(cs)) {
    const o = (was[sc] || {})[k];
    if (o && !o.bad !== !c.bad) changed[c.bad ? 'broken' : 'fixed'].push(`${sc} ${k}: ${c.bad ? c.what : o.what}`);
  }
  for (const [k, l] of Object.entries(changed)) { console.log(`${k}: ${l.length}`); l.forEach(x => console.log(`  ${x}`)); }
}

module.exports = {compare, CHECKS, judge, dump, verdicts, html};
