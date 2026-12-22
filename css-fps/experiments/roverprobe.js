// roverprobe.js page.html: the rover's animated state in the eye's portal window while turning, walking and strafing,
// sampled every ~50 ms (harness only): yaw (yt), the chassis's heading (atan2 of --rhs, --rhc), the turret's yaw on
// the chassis, the wheels' spin flags (--rw0..5: FL FR ML MR RL RR) and their animations' play state.
const L = require('../tools/lib.js');
const [src] = process.argv.slice(2);
(async () => {
  const t = await L.openAt(src, {ix0: 400, iz0: -400, iYT: 0, iPAs: 5, iPAx: 400, iPAz: -560, iPBs: 4, iPBx: 560, iPBz: -400});
  await L.ready(t);
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx, A.cy);
  const probe = (label) => t.p.evaluate((label) => {
    const r = document.querySelectorAll('.cam>.pt>.win>.vc>.bodies>.me .rch');
    const ls = getComputedStyle(document.getElementById('LS'));
    const out = [];
    for (const e of r) {
      if (!e.getClientRects().length) continue;
      const s = getComputedStyle(e), n = k => parseFloat(s.getPropertyValue('--' + k));
      const ws = [...e.querySelectorAll('.rw>.rws')].map(w => getComputedStyle(w));
      out.push(`${label} yt ${parseFloat(ls.getPropertyValue('--yt')).toFixed(2)} vx ${n('rvx').toFixed(0)} vz ${n('rvz').toFixed(0)} heading ${Math.atan2(n('rhs'), n('rhc')).toFixed(2)} ` +
               `flags ${[0, 1, 2, 3, 4, 5].map(k => s.getPropertyValue('--rw' + k).trim()).join(',')} ` +
               `play ${ws.map(w => w.animationPlayState[0] + (w.animationDirection[0] === 'r' ? '-' : '+')).join('')}`);
      break;
    }
    return out.join('\n') || label + ' (no visible rover copy)';
  }, label);
  const sample = async (label, ms) => { const t0 = Date.now(); while (Date.now() - t0 < ms) { console.log(await probe(label)); await t.p.waitForTimeout(50); } };
  await sample('rest', 150);
  // turn right: the cursor at the right edge (the zones turn the view)
  await t.p.mouse.move(A.left + A.u * t.info.consts.VW - 3, A.cy);
  await sample('turn', 500);
  await t.p.mouse.move(A.cx, A.cy);
  await sample('settle', 900);
  const ctl = {}; const h = L.hold(t, 'ArrowRight', 900, {ctl});
  await sample('strafe', 900); await h;
  await sample('stop', 400);
  const h2 = L.hold(t, 'ArrowUp', 700);
  await sample('fwd', 700); await h2;
  await sample('stop', 300);
  await t.b.close();
})();
