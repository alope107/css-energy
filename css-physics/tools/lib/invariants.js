// invariants.js: physical invariants of a rigid3d run, checked step by step (harness only). Shared by css-physics's
// tools/invariants.js and css-fps's tools/invariants.js; the states come from stepper.js.
//
// A world: the bodies (BODYINFO's shapes plus masses), the planes (tray or room), static boxes (css-fps's platforms),
// the solver's constants (read from the generator: solverConsts) and the bodies not judged (css-fps's player).
// A run: one row per step, the start first, of every body's X Y Z QX QY QZ VX VY VZ WX WY WZ SC (y points down).
// Each check below returns {n: cases judged, bad: cases failed, worst: {x, step, bodies, measured, allowed, what}}.
// The tolerances are the solver's own numbers (ARCHITECTURE.md §2, gen3d.py) and the registers' precision, not fitted
// to a run:
//   free      a body that touches nothing over a step (its gap to every body, plane and platform exceeds what the
//             step's predicted motion can close, plus CLEAR; box/box gaps are separating-axis lower bounds, so a near
//             pair is never called apart) must move as the solver's free flight says: v' = (v + g h)(1 - LIN_DAMP h),
//             w' = w (1 - ANG_DAMP h), x' = x + v' h (the solver keeps w, it has no gyroscopic term), and
//             q' = q + h/2 (0, w') q normalised (solver/state.py turned()). Two checks:
//     apart   velocity, spin and path as free flight's: no contact at a distance. Sorted by the body's nearest thing
//             (sphere/box, box/box, sphere/sphere, plane: a tray or room plane or a platform), so the hypot bug (a
//             sphere stopped by a box's square corner) shows as "apart sphere/box". The margins: var() keeps 6
//             significant digits (1e-3 px at 100-999), so a velocity rederived from two positions moves in steps of
//             1e-3 / h = 0.09 px/s; VEL_EPS is 5 of them.
//     spin    on the steps apart passed: the orientation turned by w' h (the --q<c>x clash: boxes reset upright).
//             Not judged where qw < QW_MIN: the register keeps q's vector part only, and sqrt(1 - |v|²) there is
//             resolved to ~1e-3 (and the sign flips).
//   depth     overlap of two bodies, or a body and a plane or platform: see depth() below.
//   energy    kinetic + potential energy may not rise above its lowest value so far by more than the position
//             correction can lift (m g MAXCORR for each body in contact) plus the values' precision.
//   settle    every judged body asleep (SC > SLEEP_K + 0.5) by the run's end; an awake one reports how fast it still
//             moves (creep).
//   rest      a scene placed at rest in stable contact (flat, every centre of mass over its support) moves no body
//             more than the solver lets a resting body move before it sleeps: SLOP (the contact settling) +
//             SLEEP_K × SLEEP_DX (it counts as still below SLEEP_DX a step) in position, SLEEP_K × SLEEP_DA in angle.
const CLEAR = 1.0;          // px beyond the reach of a step's predicted motion: "touches nothing"
const POS_EPS = 0.01, VEL_EPS = 0.5, W_EPS = 2e-3, ANG_EPS = 2e-3;   // the registers' precision, ×5-10

// ---- the solver's constants, from the generator's source (gen3d.py, css-fps's gen.py) -----------------------------
function solverConsts(py) {
  const num = (name, dflt) => {
    const m = py.match(new RegExp(`^${name}\\s*=\\s*(?:\\w+\\()*(?:os\\.environ\\.get\\(["']\\w+["'],\\s*)?([\\d.e-]+)`, 'm'));
    if (!m) { if (dflt !== undefined) return dflt; throw new Error(`solverConsts: no ${name} in the generator`); }
    return +m[1];
  };
  const rate = +(py.match(/^STEP\s*=\s*1\s*\/\s*float\(os\.environ\.get\(["']RATE["'],\s*([\d.]+)\)\)/m) || [])[1];
  if (!rate) throw new Error('solverConsts: no STEP');
  const sl = py.match(/^SLEEP_DX,\s*SLEEP_DA\s*=\s*([\d.e-]+),\s*([\d.e-]+)/m);
  if (!sl) throw new Error('solverConsts: no SLEEP_DX, SLEEP_DA');
  return {h: 1 / rate, g: num('GRAV'), LIN_DAMP: num('LIN_DAMP'), ANG_DAMP: num('ANG_DAMP'), SLOP: num('SLOP'),
          MAXCORR: num('MAXCORR'), MARGIN: num('MARGIN'), DENS: num('DENS'), SLEEP_K: num('SLEEP_K'),
          SLEEP_DX: +sl[1], SLEEP_DA: +sl[2], E: num('E'), MU: num('MU')};
}

// ---- vectors, quaternions (w, x, y, z), matrices -------------------------------------------------------------------
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = a => Math.hypot(a[0], a[1], a[2]);
const qmul = (a, b) => [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3], a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
  a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1], a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]];
const qnorm = q => { const l = Math.hypot(...q); return q.map(c => c / l); };
const qcanon = q => (q[0] < 0 ? q.map(c => -c) : q);
// rigid3d.py quat(): intrinsic rotations x, then y, then z
function quatEuler(ax, ay, az) {
  const q = (axis, a) => [Math.cos(a / 2), ...axis.map(c => c * Math.sin(a / 2))];
  return qmul(qmul(q([0, 0, 1], az), q([0, 1, 0], ay)), q([1, 0, 0], ax));
}
// a register's quaternion: qw from the vector part (canonical, w >= 0: ARCHITECTURE.md §1)
const qFrom = (x, y, z) => [Math.sqrt(Math.max(0, 1 - x * x - y * y - z * z)), x, y, z];
// columns: the body's axes in world space (solver/state.py rotation())
function rotm(q) {
  const [w, x, y, z] = qnorm(q);
  return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]];
}
const axes = R => [0, 1, 2].map(k => [R[0][k], R[1][k], R[2][k]]);
// solver/state.py turned(): q + ½ (0, θ) q, to first order
const turned = (q, th) => [q[0] - 0.5 * dot(th, q.slice(1)), ...add(mul(th, 0.5 * q[0]), mul(cross(th, q.slice(1)), 0.5)).map((c, i) => c + q[1 + i])];
// the angle between two orientations
const qangle = (a, b) => { const d = Math.abs(dot4(a, b)); return 2 * Math.acos(Math.min(1, d)); };
const dot4 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
// (small angles: from the vector part of a⁻¹ b, which acos loses near 1)
const qdiff = (a, b) => { const c = qmul([a[0], -a[1], -a[2], -a[3]], b); return 2 * Math.asin(Math.min(1, len(c.slice(1)))); };

// ---- shapes ---------------------------------------------------------------------------------------------------------
// mass, inertia (body frame), bounding radius: rigid3d.py mass_props()
function massProps(b, DENS) {
  const d = DENS * (b.dens || 1);
  if (b.k === 'box') {
    const [x, y, z] = b.h, m = d * 8 * x * y * z;
    return {...b, m, I: [m / 3 * (y * y + z * z), m / 3 * (x * x + z * z), m / 3 * (x * x + y * y)], R: Math.hypot(x, y, z)};
  }
  const m = d * 4 / 3 * Math.PI * b.r ** 3;
  return {...b, m, I: [0.4 * m * b.r ** 2, 0.4 * m * b.r ** 2, 0.4 * m * b.r ** 2], R: b.r};
}

const FIELDS = ['X', 'Y', 'Z', 'QX', 'QY', 'QZ', 'VX', 'VY', 'VZ', 'WX', 'WY', 'WZ', 'SC'];
const keysFor = n => { const k = []; for (let i = 0; i < n; i++) for (const f of FIELDS) k.push(f + i); return k; };
// one row (keysFor's order) as bodies: {c, q, R (axes), v, w, sc}
function unpack(row, n) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const o = i * FIELDS.length, r = row.slice(o, o + FIELDS.length);
    const q = qFrom(r[3], r[4], r[5]);
    out.push({c: [r[0], r[1], r[2]], q, A: axes(rotm(q)), v: [r[6], r[7], r[8]], w: [r[9], r[10], r[11]], sc: r[12]});
  }
  return out;
}
// a body's state as registers (q canonical: the vector part, w >= 0)
function pack(i, s) {
  const q = qcanon(qnorm(s.q));
  return {[`X${i}`]: s.c[0], [`Y${i}`]: s.c[1], [`Z${i}`]: s.c[2], [`QX${i}`]: q[1], [`QY${i}`]: q[2], [`QZ${i}`]: q[3],
          [`VX${i}`]: s.v[0], [`VY${i}`]: s.v[1], [`VZ${i}`]: s.v[2], [`WX${i}`]: s.w[0], [`WY${i}`]: s.w[1], [`WZ${i}`]: s.w[2],
          [`SC${i}`]: s.sc ?? 0};
}

// ---- gaps: > 0 apart, < 0 the overlap's depth -----------------------------------------------------------------------
// support half-width of a box (half extents h, axes A) along unit u
const extent = (h, A, u) => h[0] * Math.abs(dot(A[0], u)) + h[1] * Math.abs(dot(A[1], u)) + h[2] * Math.abs(dot(A[2], u));
// a plane: unit normal n into the world, point p
const planeGap = (b, s, pl) => dot(pl.n, sub(s.c, pl.p)) - (b.k === 'box' ? extent(b.h, s.A, pl.n) : b.r);
function sphereBox(r, c, h, bc, A) {
  const d = sub(c, bc), l = A.map(a => dot(a, d));
  const cl = l.map((x, k) => Math.max(-h[k], Math.min(h[k], x)));
  const off = Math.hypot(l[0] - cl[0], l[1] - cl[1], l[2] - cl[2]);
  if (off > 0) return off - r;
  return -(r + Math.min(...l.map((x, k) => h[k] - Math.abs(x))));
}
// separating-axis gap of two boxes: the largest separation over the 15 axes. Overlapping, its negative is the depth
// (the least translation that parts them); apart, it's a lower bound of the distance (exact when a face separates)
function boxBox(ha, ca, Aa, hb, cb, Ab) {
  const t = sub(cb, ca);
  let best = -Infinity;
  const test = u => {
    const l = len(u); if (l < 1e-6) return;
    u = mul(u, 1 / l);
    best = Math.max(best, Math.abs(dot(t, u)) - extent(ha, Aa, u) - extent(hb, Ab, u));
  };
  for (const a of Aa) test(a);
  for (const b of Ab) test(b);
  for (const a of Aa) for (const b of Ab) test(cross(a, b));
  return best;
}
function pairGap(a, sa, b, sb) {
  if (a.k === 'sph' && b.k === 'sph') return len(sub(sa.c, sb.c)) - a.r - b.r;
  if (a.k === 'sph') return sphereBox(a.r, sa.c, b.h, sb.c, sb.A);
  if (b.k === 'sph') return sphereBox(b.r, sb.c, a.h, sa.c, sa.A);
  return boxBox(a.h, sa.c, sa.A, b.h, sb.c, sb.A);
}
const ID = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
const staticGap = (b, s, st) => (b.k === 'sph' ? sphereBox(b.r, s.c, st.h, st.c, ID) : boxBox(b.h, s.c, s.A, st.h, st.c, ID));

// every gap of body i: [{other: 'body j' | plane or platform name, j (a body) or -1, gap}]
function gaps(W, S, i) {
  const b = W.bodies[i], s = S[i], out = [];
  W.bodies.forEach((o, j) => { if (j !== i) out.push({other: `body ${j}`, j, gap: pairGap(b, s, o, S[j])}); });
  for (const pl of W.planes) out.push({other: pl.name, j: -1, gap: planeGap(b, s, pl)});
  for (const st of W.statics || []) out.push({other: st.name, j: -1, gap: staticGap(b, s, st)});
  return out;
}

// ---- the checks -----------------------------------------------------------------------------------------------------
const asleep = (W, s) => s.sc > W.C.SLEEP_K + 0.5;
const fmt = (x, d = 3) => (Math.abs(x) >= 1000 ? x.toFixed(0) : x.toFixed(d));

// the whole run's states and every body's gaps per step (the checks share them)
function analyse(W, rows) {
  const n = W.bodies.length;
  const S = rows.map(r => unpack(r, n));
  const G = S.map(st => W.bodies.map((_, i) => gaps(W, st, i)));
  return {S, G, n};
}
const judged = (W, i) => !(W.skip || []).includes(i);

// what a body's nearest thing is, for sorting contacts at a distance: sphere/box, box/box, sphere/sphere, plane
// (a tray or room plane, or a platform)
const kindOf = (W, i, gp) => gp.j < 0 ? 'plane' : [W.bodies[i].k, W.bodies[gp.j].k].sort().join('/').replace('box/sph', 'sphere/box').replace('sph/sph', 'sphere/sphere');
const KINDS = ['sphere/box', 'box/box', 'sphere/sphere', 'plane'];
const QW_MIN = 0.05;   // below: the register keeps only q's vector part, qw = sqrt(1 - |v|²) is resolved to ~1e-3

// free flight over each step of a body that touches nothing: {apart: {kind: case}, spin: case}
function free(W, A) {
  const {h, g, LIN_DAMP, ANG_DAMP} = W.C, gv = [0, W.gy ?? g, 0];
  const apart = Object.fromEntries(KINDS.map(k => [k, {n: 0, bad: 0, worst: null}])), spin = {n: 0, bad: 0, worst: null, skipped: 0};
  for (let s = 0; s + 1 < A.S.length; s++) for (let i = 0; i < A.n; i++) {
    if (!judged(W, i)) continue;
    const a = A.S[s][i], b = A.S[s + 1][i], body = W.bodies[i];
    if (asleep(W, a) || asleep(W, b)) continue;
    // what this step's predicted motion could close against each other thing (the narrowphase works on the predicted
    // state: both moved by their velocities, gravity's step included, and turned, a corner sweeping |w| R h)
    let near = null, nearSlack = Infinity;
    for (const [k, gp] of A.G[s][i].entries()) {
      let reach;
      if (gp.j >= 0) { const o = A.S[s][gp.j], ob = W.bodies[gp.j];
        reach = (len(sub(a.v, o.v)) + len(a.w) * body.R + len(o.w) * ob.R + 2 * len(gv) * h) * h;
      } else reach = (len(a.v) + len(a.w) * body.R + len(gv) * h) * h;
      const slack = Math.min(gp.gap - reach, A.G[s + 1][i][k].gap) - CLEAR;
      if (slack < nearSlack) { nearSlack = slack; near = {...gp, end: A.G[s + 1][i][k].gap, reach}; }
    }
    if (nearSlack <= 0) continue;
    const damp = 1 - LIN_DAMP * h, wd = 1 - ANG_DAMP * h;
    const v = mul(add(a.v, mul(gv, h)), damp), w = mul(a.w, wd);
    // apart: the motion a contact changes (velocity, position past the free path, spin)
    const dv = len(sub(b.v, v)), dx = len(sub(b.c, add(a.c, mul(v, h)))), dw = len(sub(b.w, w));
    const vTol = VEL_EPS + 1e-4 * len(v), xTol = POS_EPS + 1e-5 * len(v), wTol = W_EPS + 1e-4 * len(w);
    const kind = kindOf(W, i, near), ap = apart[kind];
    ap.n++;
    const rv = dv / vTol, rx = dx / xTol, rw = dw / wTol, xa = Math.max(rv, rx, rw);
    if (xa > 1) {
      ap.bad++;
      const [m, al] = rv >= Math.max(rx, rw) ? [dv, vTol] : rx >= rw ? [dx, xTol] : [dw, wTol];
      if (!ap.worst || xa > ap.worst.x) ap.worst = {x: xa, step: s, bodies: near.j >= 0 ? [i, near.j] : [i], measured: m, allowed: al,
        what: `body ${i} (${body.k}) in step ${s}→${s + 1} changed velocity by ${fmt(dv, 2)} px/s (allowed ${fmt(vTol, 2)}), spin by ${fmt(dw, 3)} rad/s ` +
          `(allowed ${fmt(wTol, 3)}) and left its free path by ${fmt(dx)} px (allowed ${fmt(xTol)}), while ${fmt(near.gap, 2)} px from ${near.other}` +
          `${near.j >= 0 ? ` (${W.bodies[near.j].k})` : ''} (${fmt(near.end, 2)} after the step; the step's motion closes at most ${fmt(near.reach, 2)}) and farther from everything else: a contact at a distance`};
      continue;     // (a contact's step: its turn isn't free flight's)
    }
    // spin: the turn, by the damped spin over the step (spheres too: their orientation turns in the final state)
    if (Math.abs(a.q[0]) < QW_MIN || Math.abs(b.q[0]) < QW_MIN) { spin.skipped++; continue; }
    const qe = qcanon(qnorm(turned(a.q, mul(w, h)))), dq = qdiff(qe, b.q);
    const qTol = ANG_EPS + 0.01 * len(w) * h;
    spin.n++;
    if (dq > qTol) {
      spin.bad++;
      const turnedBy = qdiff(a.q, b.q), x = dq / qTol;
      if (!spin.worst || x > spin.worst.x) spin.worst = {x, step: s, bodies: [i], measured: dq, allowed: qTol,
        what: `body ${i} (${body.k}) in free flight (${fmt(near.gap, 1)} px from ${near.other}; velocity and spin as free flight's) turned ${fmt(turnedBy, 4)} rad in step ${s}→${s + 1}, ` +
          `expected ${fmt(len(w) * h, 4)} (|w| ${fmt(len(w), 2)} rad/s): ${fmt(dq, 4)} rad off (allowed ${fmt(qTol, 4)}); orientation ${q4(a.q)} → ${q4(b.q)}`};
    }
  }
  return {apart, spin};
}
const q4 = q => '(' + q.map(c => c.toFixed(3)).join(', ') + ')';

// overlaps. The solver leaves SLOP and pushes out at most MAXCORR more a step (solve.py: lam), after cancelling the
// approach (lvel). An overlap deeper than lim = SLOP + MAXCORR + g h² (one step's gravity) is an episode: its peak may
// be at most lim + what the step before could still close (the pair's relative speed × h: one Gauss-Seidel pass can
// leave a squeezed body that much), and it must be back under lim within ceil((peak - SLOP) / MAXCORR) + 1 steps.
function depth(W, A) {
  const {SLOP, MAXCORR, g, h} = W.C, lim = SLOP + MAXCORR + g * h * h;
  const out = {n: 0, bad: 0, worst: null, deepest: 0, lim};
  const ep = new Map();     // pair -> {start, peak, cap, steps}
  const relv = (s, i, j) => (j >= 0 ? len(sub(A.S[s][i].v, A.S[s][j].v)) : len(A.S[s][i].v));
  for (let s = 0; s < A.S.length; s++) for (let i = 0; i < A.n; i++) for (const gp of A.G[s][i]) {
    if (gp.j >= 0 && gp.j < i) continue;     // (each pair once)
    if (!judged(W, i) && !(gp.j >= 0 && judged(W, gp.j))) continue;
    out.n++;
    const d = -gp.gap, key = `${i}|${gp.other}`;
    out.deepest = Math.max(out.deepest, d);
    if (d <= lim) { ep.delete(key); continue; }
    let e = ep.get(key);
    if (!e) ep.set(key, e = {start: s, peak: 0, cap: lim + relv(Math.max(0, s - 1), i, gp.j) * h, steps: 0});
    e.steps++; e.peak = Math.max(e.peak, d);
    const long = Math.ceil((e.peak - SLOP) / MAXCORR) + 1;
    if (d > e.cap || e.steps > long) {
      out.bad++;
      const x = Math.max(d / e.cap, e.steps / long);
      if (!out.worst || x > out.worst.x) out.worst = {x, step: s, bodies: gp.j >= 0 ? [i, gp.j] : [i], measured: d, allowed: d > e.cap ? e.cap : lim,
        what: `body ${i} and ${gp.other} overlap ${fmt(d, 2)} px at step ${s}, deeper than ${fmt(lim, 2)} since step ${e.start} (${e.steps} steps, peak ${fmt(e.peak, 2)}); ` +
          `allowed: under ${fmt(lim, 2)} = SLOP ${SLOP} + MAXCORR ${MAXCORR} + g h² ${fmt(g * h * h, 2)}, or briefly up to ${fmt(e.cap, 2)} (+ the pair's approach in a step), ` +
          `recovering by MAXCORR a step (${long} steps for this peak)`};
    }
  }
  return out;
}

// energy of the judged bodies: kinetic (linear and rotational, world inertia R I Rᵀ) and potential (height -y)
function energy(W, st) {
  let E = 0;
  const gy = W.gy ?? W.C.g;
  W.bodies.forEach((b, i) => {
    if (!judged(W, i)) return;
    const s = st[i], wl = s.A.map(a => dot(a, s.w));     // spin in the body frame
    E += 0.5 * b.m * dot(s.v, s.v) + 0.5 * (b.I[0] * wl[0] ** 2 + b.I[1] * wl[1] ** 2 + b.I[2] * wl[2] ** 2) + b.m * gy * -s.c[1];
  });
  return E;
}
function energyCheck(W, A) {
  const {MAXCORR} = W.C, gy = Math.abs(W.gy ?? W.C.g);
  const E = A.S.map(st => energy(W, st));
  const out = {n: 0, bad: 0, worst: null, E};
  let lo = E[0], loStep = 0;
  for (let s = 1; s < E.length; s++) {
    // allowance: what position correction can lift (bodies in contact), plus each body's precision (m |v| VEL_EPS)
    let allow = 0;
    W.bodies.forEach((b, i) => {
      if (!judged(W, i)) return;
      const touching = A.G[s][i].some(gp => gp.gap < CLEAR) || A.G[s - 1][i].some(gp => gp.gap < CLEAR);
      allow += b.m * (len(A.S[s][i].v) * VEL_EPS + gy * POS_EPS) + (touching ? b.m * gy * MAXCORR : 0);
    });
    out.n++;
    const rise = E[s] - lo;
    if (rise > allow) {
      out.bad++;
      const x = rise / allow;
      if (!out.worst || x > out.worst.x) {
        // which bodies gained the most since the low point
        const gain = W.bodies.map((b, i) => judged(W, i) ? [i, energy({...W, skip: W.bodies.map((_, k) => k).filter(k => k !== i)}, A.S[s]) -
          energy({...W, skip: W.bodies.map((_, k) => k).filter(k => k !== i)}, A.S[loStep])] : [i, -Infinity]).sort((p, q) => q[1] - p[1]);
        out.worst = {x, step: s, bodies: [gain[0][0]], measured: rise, allowed: allow,
          what: `energy rose ${fmt(rise, 0)} above its low at step ${loStep} by step ${s} (allowed ${fmt(allow, 0)}: correction m g MAXCORR for bodies in contact + precision); ` +
            `most from body ${gain[0][0]} (+${fmt(gain[0][1], 0)})` + (gain[1] && gain[1][1] > 0 ? `, body ${gain[1][0]} (+${fmt(gain[1][1], 0)})` : '') +
            `; total ${fmt(E[0], 0)} at the start`};
      }
    }
    if (E[s] < lo) { lo = E[s]; loStep = s; }
  }
  return out;
}

// every judged body asleep at the end; the awake ones' speed over the last second (creep)
function settle(W, A) {
  const last = A.S[A.S.length - 1], k = Math.min(A.S.length - 1, Math.round(1 / W.C.h)), back = A.S[A.S.length - 1 - k];
  const awake = W.bodies.map((_, i) => i).filter(i => judged(W, i) && !asleep(W, last[i]));
  const n = W.bodies.filter((_, i) => judged(W, i)).length;
  if (!awake.length) return {n, bad: 0, worst: null};
  const rate = awake.map(i => [i, len(sub(last[i].c, back[i].c)) / (k * W.C.h), qdiff(back[i].q, last[i].q) / (k * W.C.h)]).sort((a, b) => b[1] - a[1]);
  const [i, v, w] = rate[0];
  return {n, bad: awake.length, worst: {x: v, step: A.S.length - 1, bodies: awake, measured: v, allowed: 0,
    what: `${awake.length} of ${n} bodies still awake after ${A.S.length - 1} steps (${fmt((A.S.length - 1) * W.C.h, 1)} s): ` +
      rate.map(([i, v, w]) => `body ${i} creeping ${fmt(v, 2)} px/s, turning ${fmt(w, 4)} rad/s`).join('; ')}};
}

// a resting scene: displacement and turn from the start, before sleeping
function rest(W, A) {
  const {SLOP, SLEEP_K, SLEEP_DX, SLEEP_DA} = W.C;
  const dLim = SLOP + SLEEP_K * SLEEP_DX, aLim = SLEEP_K * SLEEP_DA;
  const out = {n: 0, bad: 0, worst: null};
  for (let i = 0; i < A.n; i++) {
    if (!judged(W, i)) continue;
    out.n++;
    let md = 0, ma = 0, at = 0;
    A.S.forEach((st, s) => { const d = len(sub(st[i].c, A.S[0][i].c)), a = qdiff(A.S[0][i].q, st[i].q);
      if (d / dLim > Math.max(md / dLim, ma / aLim)) at = s; if (a / aLim > Math.max(md / dLim, ma / aLim)) at = s; md = Math.max(md, d); ma = Math.max(ma, a); });
    if (md > dLim || ma > aLim) {
      out.bad++;
      const x = Math.max(md / dLim, ma / aLim);
      if (!out.worst || x > out.worst.x) out.worst = {x, step: at, bodies: [i], measured: md, allowed: dLim,
        what: `body ${i} (${W.bodies[i].k}) placed at rest moved ${fmt(md, 2)} px and turned ${fmt(ma, 4)} rad (worst by step ${at}; allowed ${fmt(dLim, 2)} px = SLOP + SLEEP_K × SLEEP_DX, ` +
          `${fmt(aLim, 4)} rad = SLEEP_K × SLEEP_DA)`};
    }
  }
  return out;
}

// ---- seeded random scenes -------------------------------------------------------------------------------------------
function rng(seed) {     // mulberry32
  let a = seed >>> 0;
  const f = () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  f.range = (lo, hi) => lo + (hi - lo) * f();
  f.int = (lo, hi) => Math.floor(f.range(lo, hi + 1));
  f.pick = a => a[Math.floor(f() * a.length)];
  f.dir = () => { const z = f.range(-1, 1), t = f.range(0, 2 * Math.PI), r = Math.sqrt(1 - z * z); return [r * Math.cos(t), r * Math.sin(t), z]; };
  return f;
}
const still = q => ({v: [0, 0, 0], w: [0, 0, 0], sc: 0, q});

// place bodies without overlap (gap >= clear) inside the box lo..hi (y up is negative), each by make(i, r) -> state
function place(W, r, idx, make, clear = 8, tries = 400) {
  // (W.fixed: bodies already in place, e.g. css-fps's player)
  const S = W.bodies.map((_, i) => (W.fixed && W.fixed[i] ? {...W.fixed[i], A: axes(rotm(W.fixed[i].q))} : null));
  for (const i of idx) {
    let ok = false;
    for (let t = 0; t < tries && !ok; t++) {
      const s = make(i, r, S); if (!s) continue;
      s.A = axes(rotm(s.q));
      const b = W.bodies[i];
      // (a body resting on another (s.on) touches it: that pair is placed by construction)
      ok = W.planes.every(pl => planeGap(b, s, pl) >= (pl.n[1] === -1 && s.rests ? -1e-9 : clear)) &&
        (W.statics || []).every(st => staticGap(b, s, st) >= clear) &&
        S.every((o, j) => !o || j === s.on || pairGap(b, s, W.bodies[j], o) >= clear);
      if (ok) { S[i] = s; if (s.on !== undefined) S[s.on].hasTop = true; }
    }
    if (!ok) return null;
  }
  return S;
}
const randQ = r => quatEuler(r.range(-Math.PI, Math.PI), r.range(-Math.PI, Math.PI), r.range(-Math.PI, Math.PI));
const inBox = (r, W, b) => [r.range(W.box.x[0] + b.R, W.box.x[1] - b.R), r.range(W.box.y[0] + b.R, W.box.y[1] - b.R), r.range(W.box.z[0] + b.R, W.box.z[1] - b.R)];

// families: each returns {name, gy, steps, state: {i: body state}} or null (couldn't place)
const FAMILIES = {
  // zero g: everything flying and spinning, hitting each other and the walls
  tumble(W, r, idx) {
    const S = place(W, r, idx, (i) => { const b = W.bodies[i];
      return {c: inBox(r, W, b), q: randQ(r), v: mul(r.dir(), r.range(80, 400)), w: mul(r.dir(), r.range(1, 8)), sc: 0}; });
    return S && {gy: 0, steps: 240, S, judge: ['apart', 'spin', 'depth', 'energy']};
  },
  // gravity: dropped from random heights, thrown and spinning; then it must settle
  drop(W, r, idx) {
    const S = place(W, r, idx, (i) => { const b = W.bodies[i];
      return {c: inBox(r, W, b), q: randQ(r), v: [r.range(-250, 250), r.range(-200, 100), r.range(-250, 250)], w: mul(r.dir(), r.range(0, 6)), sc: 0}; });
    return S && {gy: W.C.g, steps: 720, S, judge: ['apart', 'spin', 'depth', 'energy', 'settle']};
  },
  // gravity: at rest in stable contact: flat on the floor at a random yaw, some boxes on boxes (overhanging, centre of
  // mass inside the lower box's top), spheres on the floor
  rest(W, r, idx) {
    const floorY = W.floorY ?? 0;
    // a box flat on its largest face (the up axis its shortest half extent), turned by yaw
    const flat = (i, x, z, base, yaw) => { const b = W.bodies[i], k = b.h.indexOf(Math.min(...b.h));
      const tilt = k === 0 ? quatEuler(0, 0, Math.PI / 2) : k === 2 ? quatEuler(Math.PI / 2, 0, 0) : [1, 0, 0, 0];
      const q = qmul(quatEuler(0, yaw, 0), tilt);
      return {c: [x, base - b.h[k], z], ...still(q), up: b.h[k], k, rests: true}; };
    const order = r() < 0.5 ? idx : [...idx].reverse();
    const S = place(W, r, order, (i, r, S) => {
      const b = W.bodies[i];
      const under = S.map((u, j) => (u && W.bodies[j].k === 'box' && u.on === undefined && !u.hasTop ? j : -1)).filter(j => j >= 0);
      if (b.k === 'box' && under.length && r() < 0.6) {
        // on a box: centre of mass over 70% of its top's half extents (its own frame), at any yaw: overhanging, supported
        const j = r.pick(under), u = S[j], ub = W.bodies[j], lat = [0, 1, 2].filter(k => k !== u.k);
        const at = add(u.c, add(mul(u.A[lat[0]], r.range(-0.7, 0.7) * ub.h[lat[0]]), mul(u.A[lat[1]], r.range(-0.7, 0.7) * ub.h[lat[1]])));
        const s = flat(i, at[0], at[2], u.c[1] - u.up, r.range(-Math.PI, Math.PI));
        s.on = j; s.rests = false; return s;
      }
      if (b.k === 'box') return flat(i, r.range(W.box.x[0] + b.R, W.box.x[1] - b.R), r.range(W.box.z[0] + b.R, W.box.z[1] - b.R), floorY, r.range(-Math.PI, Math.PI));
      return {c: [r.range(W.box.x[0] + b.r, W.box.x[1] - b.r), floorY - b.r, r.range(W.box.z[0] + b.r, W.box.z[1] - b.r)], ...still([1, 0, 0, 0]), rests: true};
    }, 4);
    return S && {gy: W.C.g, steps: 360, S, judge: ['rest', 'depth', 'settle'],
      note: S.map((s, i) => (s && s.on !== undefined ? `box ${i} on box ${s.on}` : null)).filter(Boolean).join(', ') || 'all on the floor'};
  },
  // zero g: a sphere passes a resting box's corner or edge d away, d from 2 px to 2 px short of where a square corner
  // would reach ((√3 - 1) r at a corner, (√2 - 1) r at an edge: the box grown by r with square corners, what the
  // hypot bug collided with); its path never comes nearer than d. With nothing else near, it must fly straight on
  corner(W, r, idx) {
    const sph = idx.filter(i => W.bodies[i].k === 'sph'), box = idx.filter(i => W.bodies[i].k === 'box');
    if (!sph.length || !box.length) return null;
    const si = r.pick(sph), bi = r.pick(box), b = W.bodies[bi], sb = W.bodies[si];
    const q = randQ(r), A = axes(rotm(q)), mid = W.mid;
    const edge = r() < 0.5, sg = [r() < 0.5 ? -1 : 1, r() < 0.5 ? -1 : 1, r() < 0.5 ? -1 : 1];
    const free = edge ? r.int(0, 2) : -1;     // an edge: the axis along it
    const loc = sg.map((s, k) => (k === free ? r.range(-0.5, 0.5) * b.h[k] : s * b.h[k]));
    const nl = sg.map((s, k) => (k === free ? 0 : s)), nn = mul(nl, 1 / len(nl));
    const corner = add(mid, A.reduce((p, a, k) => add(p, mul(a, loc[k])), [0, 0, 0]));
    const n = A.reduce((p, a, k) => add(p, mul(a, nn[k])), [0, 0, 0]);
    const reachSq = ((edge ? Math.SQRT2 : Math.sqrt(3)) - 1) * sb.r, d = r.range(2, reachSq - 2);
    // a direction across n (for an edge, also across the edge, so the path stays in the edge's region)
    let u = edge ? cross(n, A[free]) : cross(n, r.dir());
    u = mul(u, 1 / len(u));
    if (r() < 0.5) u = mul(u, -1);
    const speed = r.range(150, 400), T = 0.25;      // s from the start to the closest point
    const c0 = add(add(corner, mul(n, sb.r + d)), mul(u, -speed * T));
    const S = W.bodies.map(() => null);
    S[bi] = {c: mid, ...still(q)};
    S[si] = {c: c0, q: [1, 0, 0, 0], v: mul(u, speed), w: [0, 0, 0], sc: 0};
    // the others asleep, parked in the far corners of the floor
    const park = idx.filter(i => i !== si && i !== bi);
    const spots = W.parking.slice();
    for (const i of park) { const p = spots.shift(); if (!p) return null; const ob = W.bodies[i];
      S[i] = {c: [p[0], (W.floorY ?? 0) - (ob.k === 'box' ? ob.h[1] : ob.r), p[1]], ...still([1, 0, 0, 0]), sc: W.C.SLEEP_K + 1}; }
    for (const i of [bi, si]) S[i].A = axes(rotm(S[i].q));
    // the path must clear the walls
    const end = add(c0, mul(u, speed * 2 * T));
    if (![c0, end].every(c => W.planes.every(pl => dot(pl.n, sub(c, pl.p)) > sb.r + 10))) return null;
    return {gy: 0, steps: Math.round(2 * T / W.C.h), S, judge: ['apart', 'depth'],
      note: `sphere ${si} (r ${sb.r}) past box ${bi}'s ${edge ? 'edge' : 'corner'} ${d.toFixed(1)} px away (a square corner would reach ${((edge ? Math.SQRT2 : Math.sqrt(3)) - 1).toFixed(2)} r = ${reachSq.toFixed(1)} px)`};
  },
};

// a family's scene for seed `seed` (bodies idx: the ones it may move), as registers; null if it couldn't place them
function scene(W, family, seed, idx) {
  const fam = FAMILIES[family];
  // (a few attempts, each from its own stream: placing can fail)
  for (let a = 0; a < 20; a++) {
    const r = rng(seed * 7919 + a * 104729 + family.length * 31);
    const sc = fam(W, r, idx);
    if (!sc) continue;
    const state = {gy: sc.gy, GYP: sc.gy};
    sc.S.forEach((s, i) => { if (s) Object.assign(state, pack(i, s)); });
    return {...sc, family, seed, state};
  }
  return null;
}

module.exports = {KINDS, solverConsts, massProps, keysFor, FIELDS, unpack, pack, analyse, free, depth, energy, energyCheck, settle, rest,
                  scene, FAMILIES, rng, quatEuler, qFrom, qmul, qnorm, qcanon, rotm, axes, gaps, pairGap, planeGap, fmt, CLEAR};
